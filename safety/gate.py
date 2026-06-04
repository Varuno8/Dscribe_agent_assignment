"""The evidence-binding gate — the single choke point for writing a slot value.

This is the code that ENFORCES "no fabrication". A value may only become FILLED or
PENDING if at least one EvidenceRef with source_kind == "patient_doc" backs it. The
firewall therefore makes it structurally impossible for seed / hydradb / model-inference
"knowledge" to source a patient field. The model is never trusted to self-police; the
controller routes every proposed write through here.
"""
from __future__ import annotations

from typing import Iterable

from schema.discharge import EvidenceRef, Slot, SlotStatus


class UnsourcedWriteError(Exception):
    """Raised when a slot write lacks patient-document evidence."""


def has_patient_evidence(evidence: Iterable[EvidenceRef]) -> bool:
    return any(e.source_kind == "patient_doc" for e in evidence)


def write_slot(
    slots: dict[str, Slot],
    name: str,
    value: str | None,
    evidence: list[EvidenceRef],
    *,
    status_hint: str = "FILLED",
    note: str = "",
) -> Slot:
    """Apply a value to a slot, or refuse. Refusal raises UnsourcedWriteError; the
    controller catches it and marks the slot NEEDS_REVIEW instead of guessing.
    """
    if value is None or not str(value).strip():
        raise UnsourcedWriteError(f"empty value proposed for slot '{name}'")
    if not has_patient_evidence(evidence):
        raise UnsourcedWriteError(
            f"slot '{name}' proposed without patient-document evidence "
            f"(got: {[e.source_kind for e in evidence] or 'none'})"
        )
    slot = slots.setdefault(name, Slot(name=name))
    slot.value = str(value).strip()
    slot.provenance = list(evidence)
    slot.status = SlotStatus.PENDING if status_hint == "PENDING" else SlotStatus.FILLED
    slot.note = note
    return slot


def mark(slots: dict[str, Slot], name: str, status: SlotStatus, note: str = "") -> Slot:
    """Set a non-value status (MISSING / NEEDS_REVIEW / CONFLICT). No evidence required;
    these statuses never assert a clinical fact, they flag the absence/uncertainty of one.
    """
    slot = slots.setdefault(name, Slot(name=name))
    slot.status = status
    if note:
        slot.note = (slot.note + " | " if slot.note else "") + note
    return slot
