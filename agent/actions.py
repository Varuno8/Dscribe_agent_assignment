"""Action dispatch: AgentAction -> ToolResult. Reads/lookups are side-effect-free;
reconcile / interactions / escalate mutate working memory and auto-surface concerns
(code backstops for hard requirement 7). Every external call is wrapped in retry/fallback.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from core.config import Config
from memory.longterm import LongTermMemory
from memory.working import WorkingMemory
from safety import med_recon
from safety.retry import with_retry_fallback
from schema.agent_io import AgentAction, ProposedWrite, ToolResult
from tools import drug_interaction


@dataclass
class ExecCtx:
    cfg: Config
    wm: WorkingMemory
    longterm: LongTermMemory
    run_dir: Path
    client: object | None


def execute(action: AgentAction, ctx: ExecCtx) -> ToolResult:
    try:
        k = action.kind
        if k == "read_section":
            return _read_section(action, ctx)
        if k == "search_docs":
            return _search_docs(action, ctx)
        if k == "expand_abbreviation":
            return ToolResult(output=ctx.longterm.expand_abbreviation(action.inputs.abbreviation or ""))
        if k == "lookup_lab_range":
            return ToolResult(output=ctx.longterm.lookup_lab_range(action.inputs.lab_test or ""))
        if k == "propose_slot_value":
            return _propose(action, ctx)
        if k == "check_conflicts":
            return _check_conflicts(action, ctx)
        if k == "reconcile_medications":
            return _reconcile(action, ctx)
        if k == "check_drug_interactions":
            return _interactions(action, ctx)
        if k == "escalate":
            return _escalate(action, ctx)
        if k == "finalize":
            return ToolResult(output="finalize requested")
        return ToolResult.failure(f"unknown action '{k}'")
    except Exception as e:  # never let an action crash the loop
        return ToolResult.failure(e)


def _read_section(action: AgentAction, ctx: ExecCtx) -> ToolResult:
    key = action.inputs.section_title or action.inputs.page_range or ""
    units = ctx.wm.evidence.get(key)
    if not units:
        return ToolResult(ok=False, error=f"no section matching '{key}'")
    text = "\n\n".join(f"### {u.label()}\n{u.text}" for u in units)
    return ToolResult(output=text[:4000])


def _search_docs(action: AgentAction, ctx: ExecCtx) -> ToolResult:
    units = ctx.wm.evidence.search(action.inputs.query or "", 4)
    if not units:
        return ToolResult(ok=False, error="no matches")
    out = "\n".join(f"- {u.label()}: {u.text[:160]}" for u in units)
    return ToolResult(output=out)


def _propose(action: AgentAction, ctx: ExecCtx) -> ToolResult:
    """Validate each cited evidence ref against the real document index. A citation that
    doesn't resolve to a real section is downgraded to model_inference, which the gate
    rejects — so a fabricated citation cannot fake a source.
    """
    # capture medication lists supplied alongside the slot writes (for deterministic recon)
    if action.inputs.admission_meds:
        ctx.wm.admission_meds = action.inputs.admission_meds
    if action.inputs.discharge_meds:
        ctx.wm.discharge_meds = action.inputs.discharge_meds

    validated: list[ProposedWrite] = []
    for w in action.inputs.writes:
        if w.status_hint not in ("FILLED", "PENDING"):
            continue  # the model declined to source this slot (e.g. MISSING) — leave it MISSING
        for ev in w.evidence:
            match = _resolve_evidence(ctx, ev)
            if match:
                ev.source_kind = "patient_doc"
                ev.doc = match.doc
                ev.page_range = match.page_range          # re-stamp with the canonical clean values
                ev.section_title = match.section_title
            else:
                ev.source_kind = "model_inference"        # unverifiable citation -> gate will reject
        validated.append(w)
    return ToolResult(output=f"proposed {len(validated)} write(s)", proposed_slot_writes=validated)


def _resolve_evidence(ctx: ExecCtx, ev):
    """Match an LLM-provided citation to a real document section, tolerant of how the model
    formats it: subsection titles ('DIAGNOSIS'), 'p.1-2'-style page refs, or the section text.
    Returns the matched EvidenceUnit or None.
    """
    idx = ctx.wm.evidence
    pr = re.sub(r"^p+\.?\s*", "", (ev.page_range or "").strip(), flags=re.I)  # 'p.1-2' -> '1-2'
    for key in (ev.section_title, pr):
        if key and key.strip():
            hits = idx.get(key.strip())
            if hits:
                return hits[0]
    # last resort: the snippet text appears verbatim in a section
    snip = (ev.snippet or "").strip()
    if len(snip) >= 12:
        for u in idx.units:
            if snip[:40].lower() in u.text.lower():
                return u
    return None


def _check_conflicts(action: AgentAction, ctx: ExecCtx) -> ToolResult:
    """Run the proactive cross-source conflict sweep on demand — so detecting conflicts is a
    visible agent decision, not only a finalize-time backstop. Idempotent."""
    from safety.claim_map import ClaimMap
    flagged = ClaimMap(ctx.wm.candidates).apply(ctx.wm.slots, ctx.wm.conflicts)
    return ToolResult(output=f"conflict sweep: {len(flagged)} slot(s) in conflict"
                             + (f" ({', '.join(flagged)})" if flagged else ""))


def _reconcile(action: AgentAction, ctx: ExecCtx) -> ToolResult:
    """Pure: compute the admission-vs-discharge diff into working memory. Flagging/escalation
    of the resulting changes is decided once, centrally, by safety.escalation at finalize."""
    wm = ctx.wm
    if action.inputs.admission_meds:
        wm.admission_meds = action.inputs.admission_meds
    if action.inputs.discharge_meds:
        wm.discharge_meds = action.inputs.discharge_meds
    wm.med_changes = med_recon.diff(wm.admission_meds, wm.discharge_meds)
    wm.med_recon_done = True
    wm.tools_called.add("reconcile_medications")
    summary = f"reconciled {len(wm.med_changes)} meds: " + ", ".join(
        f"{c.drug}={c.status}" for c in wm.med_changes)
    return ToolResult(output=summary)


def _interactions(action: AgentAction, ctx: ExecCtx) -> ToolResult:
    """Pure: run the interaction lookup into working memory. Escalation is centralized."""
    wm = ctx.wm
    drugs = action.inputs.drugs or wm.discharge_meds
    if not drugs:
        return ToolResult(ok=False, error="no discharge drugs to check")
    res = with_retry_fallback(
        lambda: ToolResult(**_lookup_payload(drugs, ctx)),
        retries=ctx.cfg.tool_max_retries, label="drug_interaction.lookup",
    )
    wm.tools_called.add("check_drug_interactions")
    if res.ok:
        wm.interaction_result = {"interactions": res.interactions}
    return res


def _lookup_payload(drugs: list[str], ctx: ExecCtx) -> dict:
    out = drug_interaction.lookup(drugs, ctx.cfg.seed_dir)
    interactions = out["interactions"]
    return {"has_interactions": bool(interactions), "interactions": interactions,
            "output": f"checked {out['checked']}; {len(interactions)} interaction(s), "
                      f"{len(out['high_risk'])} high-risk drug(s)"}


def _escalate(action: AgentAction, ctx: ExecCtx) -> ToolResult:
    rec = {"type": "agent_escalation", "reason": action.inputs.reason or "(no reason given)",
           "severity": action.inputs.severity or "medium", "slot": action.target_slot}
    ctx.wm.agent_escalations.append(rec)   # emitted centrally at finalize
    return ToolResult(output=f"escalated: {rec['reason']}")
