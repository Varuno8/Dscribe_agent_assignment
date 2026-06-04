from safety import conflict, gate
from schema.discharge import Conflict, EvidenceRef, Slot, SlotStatus

EV_A = [EvidenceRef(source_kind="patient_doc", doc="rec.md", page_range="1-2",
                    section_title="DISCHARGE SUMMARY", snippet="gastroenteritis + UTI")]
EV_B = [EvidenceRef(source_kind="patient_doc", doc="rec.md", page_range="46-48",
                    section_title="ADMISSION RECORD", snippet="uncontrolled T2DM, pyelonephritis")]


def test_conflict_keeps_both_sources_and_flips_status():
    slots: dict[str, Slot] = {}
    conflicts: list[Conflict] = []
    gate.write_slot(slots, "principal_diagnosis", "Acute gastroenteritis with UTI", EV_A)

    assert conflict.would_conflict(slots, "principal_diagnosis", "Uncontrolled T2DM / pyelonephritis")
    conflict.record(slots, conflicts, "principal_diagnosis",
                    "Uncontrolled T2DM / pyelonephritis", EV_B)

    assert slots["principal_diagnosis"].status == SlotStatus.CONFLICT
    assert len(conflicts) == 1
    values = {o.value for o in conflicts[0].options}
    assert "Acute gastroenteritis with UTI" in values
    assert "Uncontrolled T2DM / pyelonephritis" in values  # BOTH kept, never arbitrated


def test_same_value_is_not_a_conflict():
    slots: dict[str, Slot] = {}
    gate.write_slot(slots, "discharge_condition", "Hemodynamically stable", EV_A)
    assert not conflict.would_conflict(slots, "discharge_condition", "hemodynamically stable")


def test_no_conflict_against_empty_slot():
    slots: dict[str, Slot] = {}
    assert not conflict.would_conflict(slots, "allergies", "Not known")
