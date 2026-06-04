from output import serializer
from safety import gate
from schema.discharge import DischargeSummary, EvidenceRef, MedChange, Slot, SlotStatus

EV = [EvidenceRef(source_kind="patient_doc", doc="rec.md", page_range="1-2", snippet="x")]


def _summary():
    s = DischargeSummary(patient_id="patient_2", slots={})
    gate.write_slot(s.slots, "discharge_condition", "Hemodynamically stable", EV)
    gate.write_slot(s.slots, "pending_results", "Urine culture awaited", EV, status_hint="PENDING")
    gate.mark(s.slots, "demographics", SlotStatus.MISSING, "name + age redacted")
    s.med_changes = [MedChange(drug="LANTUS", admission_dose="10U", discharge_dose=None,
                               status="STOPPED", flag="reconcile: change without documented reason")]
    return s


def test_missing_renders_explicitly_never_blank():
    md = serializer.render(_summary())
    assert "MISSING" in md
    assert "Patient Demographics" in md


def test_pending_rendered_with_source():
    md = serializer.render(_summary())
    assert "PENDING" in md
    assert "Urine culture awaited" in md


def test_status_banner_is_draft():
    md = serializer.render(_summary())
    assert "DRAFT" in md
    assert "REQUIRES CLINICIAN REVIEW" in md


def test_med_flag_surfaced():
    md = serializer.render(_summary())
    assert "LANTUS" in md
    assert "without documented reason" in md


def test_json_round_trips():
    js = serializer.render_json(_summary())
    assert '"patient_id": "patient_2"' in js
