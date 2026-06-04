"""Declarative registry of the required discharge-summary sections (slots).

One table owns every per-slot decision: display label, what it needs (hint), whether it is
a single-fact field (where two different cross-source values are a genuine CONFLICT) vs a
narrative/aggregate field (where a second source is complementary, not a clash), and whether
it can be PENDING. Everything else derives from here.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

SlotKind = Literal["single_fact", "narrative", "list"]


@dataclass(frozen=True)
class SlotSpec:
    name: str
    label: str
    kind: SlotKind
    conflict_meaningful: bool   # single-fact slot: differing cross-source values = real disagreement
    pending_capable: bool       # a document can mark this awaited/pending
    hint: str


SLOTS: tuple[SlotSpec, ...] = (
    SlotSpec("demographics", "Patient Demographics", "narrative", False, False,
             "name, age, sex, weight — only what the documents state; redacted fields are MISSING."),
    SlotSpec("admission_date", "Admission Date", "single_fact", True, False,
             "the date of admission, sourced from a document."),
    SlotSpec("discharge_date", "Discharge Date", "single_fact", True, False,
             "the date of discharge, sourced from a document."),
    SlotSpec("principal_diagnosis", "Principal Diagnosis", "single_fact", True, False,
             "the main diagnosis treated; if documents disagree, flag a CONFLICT."),
    SlotSpec("secondary_diagnoses", "Secondary Diagnoses", "single_fact", True, False,
             "other active diagnoses documented during the stay."),
    SlotSpec("hospital_course", "Hospital Course", "narrative", False, False,
             "concise narrative of what happened during admission, grounded in notes."),
    SlotSpec("procedures", "Procedures", "list", False, False,
             "procedures performed (e.g. catheterisation, imaging), as documented."),
    SlotSpec("discharge_medications", "Discharge Medications (changes from admission noted)", "list", False, False,
             "the discharge medication list; reconcile against admission meds."),
    SlotSpec("allergies", "Allergies", "single_fact", True, False,
             "documented drug allergies; 'Not known' is a documented value, not MISSING."),
    SlotSpec("follow_up_instructions", "Follow-up Instructions", "narrative", False, False,
             "follow-up advice / review dates as written."),
    SlotSpec("pending_results", "Pending Results", "single_fact", True, True,
             "labs/cultures the documents say are awaited/pending."),
    SlotSpec("discharge_condition", "Discharge Condition", "single_fact", True, False,
             "the patient's condition at discharge, as documented."),
)

_BY_NAME: dict[str, SlotSpec] = {s.name: s for s in SLOTS}

REQUIRED_SLOTS: list[str] = [s.name for s in SLOTS]
SLOT_LABELS: dict[str, str] = {s.name: s.label for s in SLOTS}
SLOT_HINTS: dict[str, str] = {s.name: s.hint for s in SLOTS}
CONFLICT_MEANINGFUL: set[str] = {s.name for s in SLOTS if s.conflict_meaningful}


def spec(name: str) -> Optional[SlotSpec]:
    return _BY_NAME.get(name)
