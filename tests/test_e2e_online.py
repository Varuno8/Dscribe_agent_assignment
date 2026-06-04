"""Model-driven loop (the online path), proven WITHOUT a live LLM via a scripted decider.

It establishes the things hard requirements #1 and #7 are about:
- the controller executes a genuine MULTI-STEP plan that the DECIDER chooses, one action per
  step (read -> propose -> check_conflicts -> escalate -> ... -> finalize), not a 1-shot pipeline;
- a premature `finalize` is VETOED until the safety floor (reconcile + interactions) is cleared,
  and those tool calls are first-class steps;
- the old force-swap ("LLM extraction pass complete -> deterministic completion") is GONE;
- the output is still a DRAFT with the cross-source conflict detected and every value gated.
"""
import json
from pathlib import Path

from agent.loop import run_discharge
from core import extraction
from core.config import load_config
from core.slots import CONFLICT_MEANINGFUL
from schema.agent_io import ActionInputs, AgentAction, ProposedWrite
from schema.discharge import SlotStatus

FIX = Path(__file__).parent / "fixtures"


def _propose_action(wm) -> AgentAction:
    """A propose action whose writes are all really sourced (built from the extractor candidates),
    proposing BOTH values where sources disagree."""
    writes: list[ProposedWrite] = []
    for slot, cs in wm.candidates.items():
        xs = cs.cross_source()
        chosen = xs if (slot in CONFLICT_MEANINGFUL and len(xs) >= 2) else ([cs.best()] if cs.best() else [])
        for c in chosen:
            if c is not None:
                writes.append(ProposedWrite(slot=slot, value=c.value,
                                            status_hint=c.status_hint, evidence=[c.ref()]))
    adm, dis = extraction.extract_medications(wm.evidence)
    return AgentAction(reasoning="propose every citable field; both values where sources disagree",
                       kind="propose_slot_value",
                       inputs=ActionInputs(writes=writes, admission_meds=adm, discharge_meds=dis))


class ScriptedDecider:
    """Stands in for the LLM: returns ONE chosen action per step, in a fixed sequence."""
    name = "scripted"

    def __init__(self):
        self.decided: list[str] = []

    def decide(self, wm, focus, retriever) -> AgentAction:
        n = len(self.decided)
        if n == 0:
            act = AgentAction(reasoning="read the discharge summary in full first",
                              kind="read_section", inputs=ActionInputs(section_title="DISCHARGE SUMMARY"))
        elif n == 1:
            act = _propose_action(wm)
        elif n == 2:
            act = AgentAction(reasoning="sweep all sections for cross-source disagreements",
                              kind="check_conflicts")
        elif n == 3:
            act = AgentAction(reasoning="flag the stopped insulin for the clinician",
                              kind="escalate",
                              inputs=ActionInputs(reason="insulin stopped without documented reason",
                                                  severity="high", ))
        else:
            act = AgentAction(reasoning="everything is addressed; finalize the draft", kind="finalize")
        self.decided.append(act.kind)
        return act


def _executed_kinds(trace_path: str) -> list[str]:
    kinds, notes = [], []
    for line in Path(trace_path).read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if "action_kind" in row:
            kinds.append(row["action_kind"])
        elif row.get("type") == "note":
            notes.append(row["message"])
    return kinds, notes


def test_model_driven_loop_multistep_and_safety_floor(tmp_path):
    cfg = load_config()
    cfg.patients_dir = FIX
    cfg.runs_dir = tmp_path
    cfg.google_client_email = cfg.google_private_key = cfg.google_project_id = None
    cfg.gemini_api_key = cfg.groq_api_key = cfg.openrouter_api_key = None

    dec = ScriptedDecider()
    res = run_discharge("mini_patient", cfg=cfg, decider=dec)
    assert res.ok
    s = res.summary
    executed, notes = _executed_kinds(res.trace_path)

    # 1) genuinely multi-step and model-chosen — not a single propose then a pipeline
    assert dec.decided[:4] == ["read_section", "propose_slot_value", "check_conflicts", "escalate"]
    assert len(set(executed)) >= 6, executed

    # 2) the model's finalize was VETOED until the safety floor ran (reconcile + interactions)
    assert "reconcile_medications" in executed and "check_drug_interactions" in executed
    assert executed.index("reconcile_medications") < executed.index("finalize")
    assert any("finalize vetoed" in n for n in notes)

    # 3) the old force-swap is gone
    assert not any("deterministic completion" in n for n in notes)

    # 4) still a clinically-safe DRAFT: conflict detected, meds reconciled, agent escalation surfaced
    assert "DRAFT" in s.status and "FINAL" not in s.status
    assert s.slots["principal_diagnosis"].status == SlotStatus.CONFLICT
    assert any(c.status == "STOPPED" for c in s.med_changes)
    assert any(f.get("type") == "agent_escalation" for f in s.interactions_flagged)
