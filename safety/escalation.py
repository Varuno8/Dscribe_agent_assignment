"""Single escalation policy. One function scans the final case state and emits every
"flag for clinician review" once — conflicts, unreasoned medication changes, critical
omissions (a high-risk drug stopped), drug interactions, and any explicit agent escalation.
Centralizing this removes the duplicated escalate() calls that used to live in the action
handlers and the finalize backstops.
"""
from __future__ import annotations

from pathlib import Path

from memory.working import WorkingMemory
from tools import drug_interaction, escalate

# flags that represent a safety/interaction concern (shown in the draft's review section + count)
_SAFETY_TYPES = {"critical_omission", "drug_interaction", "agent_escalation"}


def build_flags(wm: WorkingMemory, seed_dir: Path) -> list[dict]:
    flags: list[dict] = []

    # cross-source conflicts (recorded by conflict.apply)
    for c in wm.conflicts:
        flags.append({"type": "conflict", "slot": c.slot, "severity": "high",
                      "options": [o.value[:80] for o in c.options]})

    # medication reconciliation: unreasoned changes + critical omissions
    for ch in wm.med_changes:
        if ch.flag:
            flags.append({"type": "medication_reconciliation", "drug": ch.drug,
                          "change": ch.status, "detail": ch.flag})
        if ch.status == "STOPPED":
            note = drug_interaction.high_risk_note(ch.drug, seed_dir)
            if note:
                flags.append({"type": "critical_omission", "drug": ch.drug,
                              "severity": "high", "note": note})

    # drug interactions found over the discharge set
    for it in (wm.interaction_result or {}).get("interactions", []):
        flags.append({"type": "drug_interaction", **it})

    # anything the agent explicitly chose to escalate
    flags.extend(wm.agent_escalations)
    return flags


def emit(wm: WorkingMemory, run_dir: Path, seed_dir: Path) -> list[dict]:
    """Build all flags, write them to runs/<id>/flags.json, and store the safety subset on
    working memory for the draft. Returns the full flag list."""
    flags = build_flags(wm, seed_dir)
    for f in flags:
        escalate.flag(run_dir, f)
    wm.interactions_flagged = [f for f in flags if f["type"] in _SAFETY_TYPES]
    return flags
