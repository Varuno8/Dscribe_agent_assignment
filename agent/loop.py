"""The discharge controller. A real plan/act/observe/re-plan loop: one action per turn,
every proposed field-write routed through the evidence gate (or conflict recorder), a hard
step cap + no-progress breaker, and a finalize path that NEVER produces anything but a DRAFT.
"""
from __future__ import annotations

from datetime import datetime

from agent import actions, planner
from agent.actions import ExecCtx
from agent.decider import LLMDecider
from agent.heuristic import HeuristicDecider
from agent.retriever import Retriever
from core import extraction
from core.config import Config, load_config
from core.constants import DRAFT_STATUS
from ingest import loader as doc_loader
from llm.client import LLMError, get_llm_client
from memory.episodic import EpisodicTrace
from memory.longterm import LongTermMemory
from memory.working import WorkingMemory
from output import serializer
from safety import conflict, escalation, med_recon, verifier
from safety.caps import NoProgressBreaker
from safety.claim_map import ClaimMap
from schema.agent_io import ActionInputs, AgentAction, RunResult, ToolResult
from schema.discharge import SlotStatus
from tools import drug_interaction


def _run_id(patient_id: str) -> str:
    return f"{patient_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def _ensure_med_lists(wm: WorkingMemory) -> None:
    """Fill admission/discharge medication lists from the documents (via the generic structural
    extractor) if the decider didn't supply them — so reconciliation works on any path
    (LLM, offline, or backstop)."""
    if not wm.admission_meds or not wm.discharge_meds:
        adm, dis = extraction.extract_medications(wm.evidence)
        if not wm.admission_meds:
            wm.admission_meds = adm
        if not wm.discharge_meds:
            wm.discharge_meds = dis


def _auto_action(sub, wm: WorkingMemory) -> AgentAction:
    """Reconciliation and interaction checks are deterministic — run them WITHOUT spending an
    LLM 'decide' call (which matters under free-tier token-per-minute limits). Medication lists
    come from what the decider captured, else from a deterministic parse of the documents.
    """
    if sub.kind == "reconcile":
        _ensure_med_lists(wm)
        return AgentAction(
            reasoning="Deterministic medication reconciliation: diff admission vs discharge lists; "
                      "flag any change without a documented reason.",
            kind="reconcile_medications",
            inputs=ActionInputs(admission_meds=list(wm.admission_meds),
                                discharge_meds=list(wm.discharge_meds)))
    return AgentAction(
        reasoning="Deterministic drug-interaction check over the discharge medication set; surface "
                  "and escalate any interaction or high-risk drug.",
        kind="check_drug_interactions",
        inputs=ActionInputs(drugs=list(wm.discharge_meds)))


def _redact_inputs(action) -> dict:
    d = action.inputs.model_dump()
    # keep the trace readable: summarize bulky fields
    if d.get("writes"):
        d["writes"] = [{"slot": w["slot"], "value": (w.get("value") or "")[:100],
                        "status": w.get("status_hint"),
                        "evidence": [e.get("section_title") or e.get("page_range") for e in w.get("evidence", [])]}
                       for w in d["writes"]]
    return {k: v for k, v in d.items() if v}


def _apply_writes(wm: WorkingMemory, result: ToolResult) -> None:
    # conflict.apply owns the policy: gate-write, record a cross-source conflict, or skip.
    for pw in result.proposed_slot_writes:
        if pw.slot in wm.slots:
            conflict.apply(wm.slots, wm.conflicts, pw)


def _print_step(step: int, action, result: ToolResult, nxt: str) -> None:
    print(f"\n── step {step} ── {action.kind}")
    print(f"   reasoning : {action.reasoning[:200]}")
    r = result.summary()
    print(f"   result    : ok={r['ok']} {r['error'] or r['output'][:160]}")
    if r["writes"]:
        for w in r["writes"]:
            print(f"     write   : {w['slot']} = {w['value']!r} [{w['status']}] <- {w['evidence']}")
    print(f"   next      : {nxt[:160]}")


def _ensure_reconciled(wm: WorkingMemory, cfg: Config) -> None:
    """Backstop: make sure reconciliation + the interaction lookup ran (pure — no escalation;
    flags are emitted once, centrally, by safety.escalation)."""
    _ensure_med_lists(wm)
    if wm.discharge_meds and not wm.med_recon_done:
        wm.med_changes = med_recon.diff(wm.admission_meds, wm.discharge_meds)
        wm.med_recon_done = True
    if wm.discharge_meds and "check_drug_interactions" not in wm.tools_called:
        try:
            wm.interaction_result = drug_interaction.lookup(wm.discharge_meds, cfg.seed_dir)
            wm.tools_called.add("check_drug_interactions")
        except Exception:
            pass


def _finalize(cfg, wm, trace, run_dir, run_id, client) -> RunResult:
    # Proactive conflict sweep: independent of what the decider proposed, record a CONFLICT for
    # any single-fact slot whose sources disagree (hard requirement #6, structurally guaranteed).
    flagged = ClaimMap(wm.candidates).apply(wm.slots, wm.conflicts)
    if flagged:
        trace.note(f"claim_map: cross-source conflicts on {flagged}")
    _ensure_reconciled(wm, cfg)
    escalation.emit(wm, run_dir, cfg.seed_dir)   # the ONE place flags are written

    summary = wm.to_discharge_summary()
    summary.status = DRAFT_STATUS  # never FINAL

    report = verifier.no_fabrication_pass(client, cfg, summary, wm.evidence)
    for f in report.findings:
        if not f.supported:
            summary.demote(f.slot, SlotStatus.NEEDS_REVIEW, f"verifier: {f.reason}")
            summary.review_findings.append(f"{f.slot}: {f.reason}")

    draft_md = serializer.render(summary)
    (run_dir / "draft.md").write_text(draft_md, encoding="utf-8")
    (run_dir / "draft.json").write_text(serializer.render_json(summary), encoding="utf-8")
    trace.note(f"finalized: {sum(1 for s in summary.slots.values() if s.status == SlotStatus.FILLED)} filled, "
               f"{len(summary.conflicts)} conflicts, {len(summary.interactions_flagged)} flags")
    return RunResult(ok=True, run_id=run_id, summary=summary,
                     draft_path=str(run_dir / "draft.md"), trace_path=str(trace.path))


def run_discharge(patient_id: str, *, verbose: bool = False, cfg: Config | None = None,
                  decider=None) -> RunResult:
    cfg = cfg or load_config()
    run_id = _run_id(patient_id)
    run_dir = cfg.runs_dir / run_id
    trace = EpisodicTrace(run_dir)

    evidence = doc_loader.load(cfg.patient_dir(patient_id),
                               fallback_file=cfg.root / f"{patient_id}_medical_record.md")
    if not evidence.units:
        trace.note("no_source_documents")
        return RunResult.error_result(run_id, f"no source documents for patient '{patient_id}'")

    client = get_llm_client(cfg)
    wm = WorkingMemory(patient_id, evidence)
    wm.candidates = extraction.extract_candidates(evidence)   # generic structural claim map
    longterm = LongTermMemory(cfg)
    retriever = Retriever(evidence)
    breaker = NoProgressBreaker(cfg.no_progress_limit)
    # The online decider (an injected one for tests, else the LLM) drives every step over the full
    # action space. Only if no online decider is available do we run the offline deterministic
    # decider — which still plugs into the same gates and always produces a draft.
    online = decider or (LLMDecider(client, cfg, longterm) if client.available else None)
    heuristic = None if online is not None else HeuristicDecider()
    llm_fails = 0
    trace.note(f"loaded {len(evidence.units)} sections; "
               f"decider={'offline-deterministic' if heuristic else getattr(online, 'name', client.provider)}")

    for step in range(cfg.step_cap):                       # ── HARD STEP CAP
        if heuristic is not None:
            # ---- OFFLINE deterministic path: the planner drives, no LLM call ----
            sub = planner.replan(wm)
            if sub.kind == "finalize":
                trace.note("planner: all slots resolved/unsourceable -> finalize")
                break
            if sub.kind in ("reconcile", "interactions"):
                action = _auto_action(sub, wm)
            else:
                action = heuristic.decide(wm, sub, retriever)
        else:
            # ---- ONLINE model-driven path: the model chooses ONE action each step ----
            focus = planner.focus(wm)                       # retrieval focus only; model picks the action
            try:
                action = online.decide(wm, focus, retriever)
            except LLMError as e:
                llm_fails += 1
                trace.step(step, f"decide failed: {e}", "decide_error", {},
                           {"ok": False, "error": str(e)[:200]}, "")
                if llm_fails >= 2:  # the LLM is unusable -> degrade to the offline decider
                    heuristic = HeuristicDecider()
                    breaker = NoProgressBreaker(cfg.no_progress_limit)
                    trace.note("LLM repeatedly failed -> falling back to offline deterministic decider")
                continue
            # Safety-floor veto: a finalize is not allowed until medications are reconciled and
            # interactions checked. If the model finalizes early, run the missing mandatory step
            # instead (the model can also choose to run these itself — hard requirement #7).
            if action.kind == "finalize":
                floor = planner.safety_floor(wm)
                if floor:
                    _ensure_med_lists(wm)
                    action = _auto_action(planner.SubGoal(floor[0], "", ""), wm)
                    trace.note(f"finalize vetoed; running mandatory '{floor[0]}' first")

        ctx = ExecCtx(cfg, wm, longterm, run_dir, client)
        result = actions.execute(action, ctx)
        _apply_writes(wm, result)

        nxt = planner.replan(wm)
        trace.step(step, action.reasoning, action.kind, _redact_inputs(action), result.summary(), nxt.description)
        if verbose:
            _print_step(step, action, result, nxt.description)
        longterm.mirror_async(patient_id, trace.last() or {})

        if action.kind == "finalize":
            trace.note("model requested finalize")
            break
        if breaker.update(wm.fingerprint()):
            trace.note("no_progress_breaker_tripped")
            break
    else:
        trace.note(f"step_cap_reached ({cfg.step_cap})")

    # if we degraded to the offline decider, the LLM verifier would just 403 — use structural-only
    eff_client = None if heuristic is not None else client
    return _finalize(cfg, wm, trace, run_dir, run_id, eff_client)
