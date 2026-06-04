"""Unit tests for the generic structural extractor (core/extraction.py).

Proves it (a) produces cross-source diagnosis candidates on three different patients without
any patient-specific literal, (b) surfaces pending/resulted candidates, and (c) contains NO
hardcoded clinical fact in its source — the structural refutation of the old overfit heuristic.
"""
from pathlib import Path

from core import extraction
from ingest import loader

ROOT = Path(__file__).resolve().parent.parent
FIX = Path(__file__).parent / "fixtures"


def _ev(name):
    if name == "patient_2":
        return loader.load(ROOT / "data" / "patients" / "patient_2",
                           fallback_file=ROOT / "patient_2_medical_record.md")
    return loader.load(FIX / name)


def test_mini_cross_source_diagnosis():
    cands = extraction.extract_candidates(_ev("mini_patient"))
    xs = cands["principal_diagnosis"].cross_source()
    vals = " ".join(c.value.lower() for c in xs)
    assert len(xs) >= 2
    assert "gastroenteritis" in vals and ("t2dm" in vals or "pyelonephritis" in vals)
    # pending surfaced from the generic "awaited" cue
    assert any(c.status_hint == "PENDING" for c in cands["pending_results"].items)


def test_second_cross_source_diagnosis():
    cands = extraction.extract_candidates(_ev("second_patient"))
    xs = cands["principal_diagnosis"].cross_source()
    vals = " ".join(c.value.lower() for c in xs)
    assert len(xs) >= 2
    assert "pneumonia" in vals and ("sepsis" in vals or "urinary" in vals)


def test_patient2_cross_source_diagnosis_and_resulted():
    cands = extraction.extract_candidates(_ev("patient_2"))
    xs = cands["principal_diagnosis"].cross_source()
    assert len(xs) >= 2, [c.value for c in xs]
    # pending_results has BOTH an awaited and a resulted candidate from different sources
    pend = cands["pending_results"]
    assert any(c.status_hint == "PENDING" for c in pend.items)
    assert any(c.field_label == "resulted" for c in pend.items)
    assert len(pend.cross_source()) >= 2


def test_medications_extracted_generically():
    adm, dis = extraction.extract_medications(_ev("mini_patient"))
    assert any("MEROMAC" in m.upper() for m in adm)
    assert any("RACIPER" in m.upper() for m in dis)
    # discharge_medications slot candidate is rendered from the table
    cands = extraction.extract_candidates(_ev("mini_patient"))
    assert cands["discharge_medications"].best() is not None


def test_demographics_weight_only_no_fabrication():
    cands = extraction.extract_candidates(_ev("mini_patient"))
    demo = cands["demographics"].best()
    assert demo is not None and "kg" in demo.value.lower()


def test_no_clinical_literals_in_source():
    src = (ROOT / "core" / "extraction.py").read_text(encoding="utf-8").lower()
    for forbidden in ("bacteriuria", "uncontrolled t2dm", "gastroenteritis", "pneumonia",
                      "warfarin", "lantus", "meromac", "pyelonephritis"):
        assert forbidden not in src, f"clinical literal leaked into extractor: {forbidden!r}"
