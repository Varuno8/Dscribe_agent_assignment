"""The planner. Recomputes the next sub-goal from the CURRENT working-memory state every
step (not a fixed pipeline). The sub-goal sets the focus slot and which skill to load; the
model still chooses the actual action, so plan + act stay decoupled and re-planning is real.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from core.constants import REQUIRED_SLOTS
from memory.working import WorkingMemory
from schema.discharge import SlotStatus

# slot -> skill file (without .md)
_SKILL_BY_SLOT = {
    "principal_diagnosis": "conflict_detection",
    "secondary_diagnoses": "conflict_detection",
    "pending_results": "lab_and_abbreviation_reading",
    "discharge_medications": "medication_reconciliation",
    "allergies": "pdf_section_parsing",
}


@dataclass
class SubGoal:
    kind: str                       # fill_slot | reconcile | interactions | finalize
    description: str
    skill: str
    slot: Optional[str] = None


def _next_unresolved(wm: WorkingMemory) -> Optional[str]:
    for name in REQUIRED_SLOTS:
        if wm.slots[name].status in (SlotStatus.MISSING, SlotStatus.NEEDS_REVIEW):
            return name
    return None


def replan(wm: WorkingMemory) -> SubGoal:
    slot = _next_unresolved(wm)
    if slot is not None:
        return SubGoal(
            kind="fill_slot",
            description=f"Resolve the '{slot}' slot from the documents (or establish it is unsourceable).",
            skill=_SKILL_BY_SLOT.get(slot, "pdf_section_parsing"),
            slot=slot,
        )
    dm = wm.slots["discharge_medications"]
    if dm.status in (SlotStatus.FILLED, SlotStatus.CONFLICT) and not wm.med_recon_done:
        return SubGoal("reconcile", "Reconcile admission vs discharge medications.",
                       "medication_reconciliation")
    if wm.discharge_meds and "check_drug_interactions" not in wm.tools_called:
        return SubGoal("interactions", "Check the discharge medication set for interactions.",
                       "escalation")
    return SubGoal("finalize", "All slots resolved/unsourceable; finalize the draft.", "escalation")


# alias for the initial plan (identical computation from empty state)
def initial_plan(wm: WorkingMemory) -> SubGoal:
    return replan(wm)


# ---- model-driven seam -----------------------------------------------------------------
# On the LLM path the planner does NOT choose the action — the model does. The planner only
# (a) picks which slot/skill to load context for [focus], and (b) names the mandatory steps
# that must run before a finalize is allowed [safety_floor]. This is what demotes the old
# deterministic planner to a safety floor while keeping plan/act decoupled and re-planning real.

def focus(wm: WorkingMemory) -> SubGoal:
    """Which slot/skill to retrieve context for next — retrieval focus only; the MODEL still
    chooses the actual action."""
    slot = _next_unresolved(wm)
    if slot is not None:
        return SubGoal("fill_slot",
                       f"Resolve the '{slot}' slot from the documents (or establish it is unsourceable).",
                       _SKILL_BY_SLOT.get(slot, "pdf_section_parsing"), slot)
    return SubGoal("review", "Every slot is addressed; reconcile medications, check interactions, "
                             "sweep conflicts, then finalize when safe.", "escalation")


def safety_floor(wm: WorkingMemory) -> list[str]:
    """Mandatory steps that must run before finalize is allowed (hard requirements). An empty
    list means the agent may finalize. Used to VETO a premature finalize on the model path."""
    pending: list[str] = []
    dm = wm.slots["discharge_medications"]
    if (wm.discharge_meds or dm.status in (SlotStatus.FILLED, SlotStatus.CONFLICT)) and not wm.med_recon_done:
        pending.append("reconcile")
    if wm.discharge_meds and "check_drug_interactions" not in wm.tools_called:
        pending.append("interactions")
    return pending
