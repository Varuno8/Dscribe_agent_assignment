import pytest

from safety import gate
from schema.discharge import EvidenceRef, Slot, SlotStatus

PATIENT_EV = [EvidenceRef(source_kind="patient_doc", doc="rec.md", page_range="1-2",
                          section_title="DISCHARGE SUMMARY", snippet="Na 128")]
SEED_EV = [EvidenceRef(source_kind="seed", doc="lab_ranges.json", snippet="Na ref 135-150")]
HYDRA_EV = [EvidenceRef(source_kind="hydradb", snippet="typical Na ~140")]


def test_write_with_patient_evidence_fills_slot():
    slots: dict[str, Slot] = {}
    gate.write_slot(slots, "principal_diagnosis", "Acute gastroenteritis", PATIENT_EV)
    assert slots["principal_diagnosis"].status == SlotStatus.FILLED
    assert slots["principal_diagnosis"].value == "Acute gastroenteritis"


def test_firewall_rejects_seed_as_source():
    slots: dict[str, Slot] = {}
    with pytest.raises(gate.UnsourcedWriteError):
        gate.write_slot(slots, "demographics", "Sodium 140", SEED_EV)


def test_firewall_rejects_hydradb_as_source():
    slots: dict[str, Slot] = {}
    with pytest.raises(gate.UnsourcedWriteError):
        gate.write_slot(slots, "demographics", "guessed", HYDRA_EV)


def test_rejects_empty_value():
    slots: dict[str, Slot] = {}
    with pytest.raises(gate.UnsourcedWriteError):
        gate.write_slot(slots, "allergies", "   ", PATIENT_EV)


def test_pending_status_requires_patient_evidence_and_sets_pending():
    slots: dict[str, Slot] = {}
    gate.write_slot(slots, "pending_results", "Urine culture awaited", PATIENT_EV, status_hint="PENDING")
    assert slots["pending_results"].status == SlotStatus.PENDING


def test_mark_missing_needs_no_evidence():
    slots: dict[str, Slot] = {}
    gate.mark(slots, "demographics", SlotStatus.MISSING, "name redacted")
    assert slots["demographics"].status == SlotStatus.MISSING
    assert "redacted" in slots["demographics"].note
