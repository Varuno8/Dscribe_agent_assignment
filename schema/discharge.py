"""Evidence-bound clinical data model.

The central safety idea lives in `Slot`: a value may only be `FILLED` if at least
one `EvidenceRef` with source_kind == "patient_doc" backs it. The gate
(safety/gate.py) enforces this; the model is never trusted to self-police.
"""
from __future__ import annotations

from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field

from core.constants import DRAFT_STATUS


class SlotStatus(str, Enum):
    FILLED = "FILLED"          # sourced from this patient's documents
    PENDING = "PENDING"        # a document explicitly says the result is awaited
    MISSING = "MISSING"        # required, but not found in any document
    CONFLICT = "CONFLICT"      # two or more documents disagree
    NEEDS_REVIEW = "NEEDS_REVIEW"  # filled but low-confidence / gate-demoted / flagged


SourceKind = Literal["patient_doc", "seed", "hydradb", "model_inference"]


class EvidenceRef(BaseModel):
    """Where a value came from. Only source_kind == 'patient_doc' may source a slot."""
    source_kind: SourceKind = "patient_doc"
    doc: str = ""
    page_range: Optional[str] = None
    section_title: Optional[str] = None
    snippet: str = Field(default="", max_length=600)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)

    def cite(self) -> str:
        parts: list[str] = []
        if self.doc:
            parts.append(self.doc)
        if self.page_range:
            parts.append(f"p.{self.page_range}")
        if self.section_title:
            parts.append(self.section_title)
        return " · ".join(parts) if parts else "(no citation)"


class Slot(BaseModel):
    name: str
    value: Optional[str] = None
    status: SlotStatus = SlotStatus.MISSING
    provenance: list[EvidenceRef] = Field(default_factory=list)
    note: str = ""

    def has_patient_evidence(self) -> bool:
        return any(e.source_kind == "patient_doc" for e in self.provenance)


class MedChange(BaseModel):
    drug: str
    admission_dose: Optional[str] = None
    discharge_dose: Optional[str] = None
    status: Literal["UNCHANGED", "ADDED", "STOPPED", "CHANGED", "UNKNOWN"] = "UNKNOWN"
    documented_reason: Optional[str] = None
    flag: Optional[str] = None
    provenance: list[EvidenceRef] = Field(default_factory=list)


class ConflictOption(BaseModel):
    value: str
    evidence: EvidenceRef


class Conflict(BaseModel):
    slot: str
    options: list[ConflictOption] = Field(default_factory=list)
    note: str = "Conflicting sources — clinician must resolve."


class DischargeSummary(BaseModel):
    patient_id: str
    status: str = DRAFT_STATUS
    slots: dict[str, Slot] = Field(default_factory=dict)
    med_changes: list[MedChange] = Field(default_factory=list)
    conflicts: list[Conflict] = Field(default_factory=list)
    interactions_flagged: list[dict] = Field(default_factory=list)
    review_findings: list[str] = Field(default_factory=list)

    def demote(self, slot: str, to: SlotStatus, reason: str) -> None:
        s = self.slots.get(slot)
        if s is not None:
            s.status = to
            s.note = (s.note + " | " if s.note else "") + reason
