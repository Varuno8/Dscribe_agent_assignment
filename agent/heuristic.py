"""Deterministic offline decider — the fallback "brain" when no LLM is reachable.

It plugs into the SAME controller loop and the SAME gates as the LLM decider. Every value it
proposes comes from the generic structural extractor (`core/extraction`), each citing a real
document section, so the evidence gate, conflict detector, medication reconciliation and
escalation all run for real.

It contains NO patient-specific or clinical-fact literals and does NOT fabricate: anything the
extractor cannot source is simply not proposed (it stays MISSING). Because it reads document
STRUCTURE, not memorized values, it works on any patient that follows the source-note
conventions — not just the demo patient.
"""
from __future__ import annotations

from core import extraction
from core.slots import CONFLICT_MEANINGFUL
from memory.working import WorkingMemory
from schema.agent_io import ActionInputs, AgentAction, ProposedWrite


class HeuristicDecider:
    def __init__(self) -> None:
        self._extracted = False

    def decide(self, wm: WorkingMemory, sub, retriever=None) -> AgentAction:
        # One structural extraction pass; the controller then runs reconcile + interactions
        # deterministically. Remaining unsourced slots stay MISSING.
        if not self._extracted:
            self._extracted = True
            return self._extract(wm)
        return AgentAction(reasoning="Offline extraction complete; remaining unsourced slots stay "
                                     "MISSING. Finalizing the draft for clinician review.",
                           kind="finalize")

    def _extract(self, wm: WorkingMemory) -> AgentAction:
        cands = wm.candidates or extraction.extract_candidates(wm.evidence)
        writes: list[ProposedWrite] = []
        for slot, cs in cands.items():
            # For single-fact slots, propose EVERY distinct cross-source value so a genuine
            # disagreement is recorded as a conflict (never resolved). Other slots take the single
            # best-sourced candidate.
            xs = cs.cross_source()
            chosen = xs if (slot in CONFLICT_MEANINGFUL and len(xs) >= 2) else \
                ([cs.best()] if cs.best() else [])
            for c in chosen:
                if c is not None:
                    writes.append(ProposedWrite(slot=slot, value=c.value,
                                                status_hint=c.status_hint, evidence=[c.ref()]))
        adm, dis = extraction.extract_medications(wm.evidence)
        return AgentAction(
            reasoning="Offline decider: proposing every field the generic structural extractor can "
                      "source directly from the documents — including BOTH values where two sources "
                      "disagree, so the disagreement is recorded as a conflict, not resolved.",
            kind="propose_slot_value",
            inputs=ActionInputs(writes=writes, admission_meds=adm, discharge_meds=dis),
        )
