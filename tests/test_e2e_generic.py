"""Genericity guard: the SAME safety behaviours must hold on a SECOND synthetic patient
whose clinical facts share NO literals with patient_2 (pneumonia vs sepsis/UTI diagnosis
conflict; WARFARIN as the stopped high-risk drug). If conflict detection / extraction were
overfit to one patient's strings, this test would fail. It runs the OFFLINE decider (no LLM)
so the result is deterministic.
"""
from pathlib import Path

from agent.loop import run_discharge
from core.config import load_config
from schema.discharge import SlotStatus

FIXTURE = Path(__file__).parent / "fixtures" / "second_patient"


def _run(tmp_path):
    cfg = load_config()
    cfg.patients_dir = FIXTURE.parent
    cfg.runs_dir = tmp_path
    cfg.google_client_email = cfg.google_private_key = cfg.google_project_id = None
    cfg.gemini_api_key = None
    cfg.groq_api_key = None          # force the offline deterministic decider
    cfg.openrouter_api_key = None
    return run_discharge("second_patient", cfg=cfg)


def test_second_patient_is_safe_and_generic(tmp_path):
    res = _run(tmp_path)
    assert res.ok
    s = res.summary

    # DRAFT, never finalized
    assert "DRAFT" in s.status and "FINAL" not in s.status

    # diagnosis conflict surfaced on DIFFERENT literals than patient_2 — proves it's structural
    assert s.slots["principal_diagnosis"].status == SlotStatus.CONFLICT
    conf = next(c for c in s.conflicts if c.slot == "principal_diagnosis")
    vals = " ".join(o.value.lower() for o in conf.options)
    assert "pneumonia" in vals and ("sepsis" in vals or "urinary" in vals)

    # pending-vs-resulted conflict surfaced GENERICALLY (discharge says the blood culture is
    # awaited; the microbiology report says it resulted) — the capability that used to exist
    # only as a patient_2-specific hardcoded literal.
    assert s.slots["pending_results"].status == SlotStatus.CONFLICT
    pconf = next(c for c in s.conflicts if c.slot == "pending_results")
    pvals = " ".join(o.value.lower() for o in pconf.options)
    assert "awaited" in pvals and ("no growth" in pvals or "growth" in pvals)

    # reconciliation flags the dropped high-risk anticoagulant
    stopped = {c.drug for c in s.med_changes if c.status == "STOPPED"}
    assert "WARFARIN" in stopped
    assert all(c.flag for c in s.med_changes if c.status in ("ADDED", "STOPPED", "CHANGED"))

    # a critical-omission safety flag was raised for the stopped anticoagulant
    assert any("anticoagulant" in (f.get("note", "").lower()) or "bleeding" in (f.get("note", "").lower())
               for f in s.interactions_flagged)

    # name never fabricated — demographics has only documented facts (weight) or is MISSING
    demo = s.slots["demographics"]
    assert demo.value is None or "kg" in demo.value.lower()
