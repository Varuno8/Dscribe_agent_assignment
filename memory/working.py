"""Working memory: the bounded, per-run case state. Pure in-process (no network) so
nothing on the hot path can stall. Holds the slots, the evidence index, the reconciled
medication lists/changes, escalated interactions, and a small scratchpad.
"""
from __future__ import annotations

import hashlib
from collections import deque

from core.constants import REQUIRED_SLOTS, SLOT_HINTS, SLOT_LABELS
from ingest.evidence import EvidenceIndex
from schema.discharge import Conflict, DischargeSummary, MedChange, Slot, SlotStatus


class WorkingMemory:
    def __init__(self, patient_id: str, evidence: EvidenceIndex):
        self.patient_id = patient_id
        self.evidence = evidence
        self.slots: dict[str, Slot] = {name: Slot(name=name) for name in REQUIRED_SLOTS}
        self.conflicts: list[Conflict] = []
        self.med_changes: list[MedChange] = []
        self.admission_meds: list[str] = []
        self.discharge_meds: list[str] = []
        self.interactions_flagged: list[dict] = []   # safety flags for the draft (set at finalize)
        self.interaction_result: dict | None = None   # raw drug-interaction lookup result
        self.agent_escalations: list[dict] = []        # explicit agent-chosen escalations
        self.scratch: deque[str] = deque(maxlen=12)
        self.tools_called: set[str] = set()
        self.med_recon_done = False
        self.candidates: dict = {}   # slot -> CandidateSet (generic extractor; for ClaimMap + offline fill)

    # ---- progress tracking -------------------------------------------------
    def fingerprint(self) -> str:
        parts = [f"{n}:{s.status.value}:{len(s.provenance)}" for n, s in sorted(self.slots.items())]
        parts.append(f"conf:{len(self.conflicts)}")
        parts.append(f"med:{len(self.med_changes)}:{self.med_recon_done}")
        parts.append(f"int:{len(self.interactions_flagged)}")
        return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]

    def unresolved(self) -> list[str]:
        return [n for n, s in self.slots.items()
                if s.status in (SlotStatus.MISSING, SlotStatus.NEEDS_REVIEW)]

    def add_scratch(self, msg: str) -> None:
        self.scratch.append(msg)

    # ---- context rendering for the LLM ------------------------------------
    def render_state(self) -> str:
        lines = [f"# CURRENT CASE STATE — patient: {self.patient_id}", "", "## Required slots:"]
        for name in REQUIRED_SLOTS:
            s = self.slots[name]
            val = (s.value or "")[:140]
            lines.append(f"- {SLOT_LABELS[name]} [{name}] :: {s.status.value}"
                         + (f" = {val}" if val else "")
                         + (f"  (hint: {SLOT_HINTS[name]})" if s.status == SlotStatus.MISSING else ""))
        lines.append("")
        lines.append("## Available document sections (cite these as page_range + section_title):")
        for t in self.evidence.titles():
            lines.append(f"- {t}")
        if self.admission_meds or self.discharge_meds:
            lines.append("")
            lines.append(f"## Captured admission meds: {self.admission_meds or '(none yet)'}")
            lines.append(f"## Captured discharge meds: {self.discharge_meds or '(none yet)'}")
            lines.append(f"## Medication reconciliation done: {self.med_recon_done}")
        if self.conflicts:
            lines.append("")
            lines.append(f"## Open conflicts: {[c.slot for c in self.conflicts]}")
        if self.scratch:
            lines.append("")
            lines.append("## Recent notes:")
            lines.extend(f"- {m}" for m in self.scratch)
        return "\n".join(lines)

    # ---- finalize ----------------------------------------------------------
    def to_discharge_summary(self) -> DischargeSummary:
        return DischargeSummary(
            patient_id=self.patient_id,
            slots=self.slots,
            med_changes=self.med_changes,
            conflicts=self.conflicts,
            interactions_flagged=self.interactions_flagged,
        )
