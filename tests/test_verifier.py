"""The stricter no-fabrication verifier (structural path). It must (a) accept a value the cited
text supports, (b) reject a value carrying a number/date NOT in the cited text, and (c) reject a
value that shares only a minority of its words — the case the old ≥1/3-overlap rule let through.
"""
from ingest.evidence import EvidenceIndex, EvidenceUnit
from safety import verifier
from schema.discharge import EvidenceRef, Slot, SlotStatus


def _idx(text: str) -> EvidenceIndex:
    return EvidenceIndex(units=[EvidenceUnit(doc="d.md", section_title="LABS", page_range="1", text=text)])


def _slot(value: str) -> Slot:
    return Slot(name="x", value=value, status=SlotStatus.FILLED,
                provenance=[EvidenceRef(source_kind="patient_doc", doc="d.md",
                                        section_title="LABS", page_range="1")])


def test_accepts_supported_value():
    assert verifier._structurally_supported(_slot("Weight 70 kg"), _idx("Weight: 70 kg recorded today"))


def test_rejects_invented_number():
    # cited text says 70 kg; the value claims 88 kg -> 88 is fabricated -> unsupported
    assert not verifier._structurally_supported(_slot("Weight 88 kg"), _idx("Weight: 70 kg recorded today"))


def test_rejects_invented_date():
    assert not verifier._structurally_supported(
        _slot("Discharged 09/03/2026"), _idx("Date of discharge: 02/03/2026"))


def test_rejects_minority_word_overlap_that_old_rule_passed():
    # only "stable" overlaps (1 of 4 content words) — old >=1/3 rule passed this; the new one must not
    src = "Hemodynamically stable at discharge"
    assert not verifier._structurally_supported(_slot("severe sepsis with stable shock"), _idx(src))
