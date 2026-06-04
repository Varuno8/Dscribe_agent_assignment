"""End-to-end test of the controller using the OFFLINE deterministic decider (no LLM),
asserting the core safety behaviours on a tiny synthetic record:
conflict kept (not arbitrated), pending surfaced, medication reconciliation flags the
dropped insulin/meropenem, name/age stay MISSING, and the output is a DRAFT.
"""
import os
from pathlib import Path

from agent.loop import run_discharge
from core.config import load_config
from schema.discharge import SlotStatus

FIXTURE = Path(__file__).parent / "fixtures" / "mini_patient"


def _run(tmp_path):
    cfg = load_config()
    # point the agent at the fixture + an isolated runs dir; force offline decider
    cfg.patients_dir = FIXTURE.parent
    cfg.runs_dir = tmp_path
    cfg.google_client_email = cfg.google_private_key = cfg.google_project_id = None
    cfg.gemini_api_key = None
    cfg.groq_api_key = None          # force the offline deterministic decider for a deterministic test
    cfg.openrouter_api_key = None
    return run_discharge("mini_patient", cfg=cfg)


def test_offline_run_is_safe(tmp_path):
    res = _run(tmp_path)
    assert res.ok
    s = res.summary

    # DRAFT, never finalized
    assert "DRAFT" in s.status and "FINAL" not in s.status

    # conflict between discharge-summary diagnosis and admission diagnosis, BOTH kept
    assert s.slots["principal_diagnosis"].status == SlotStatus.CONFLICT
    conf = next(c for c in s.conflicts if c.slot == "principal_diagnosis")
    vals = " ".join(o.value.lower() for o in conf.options)
    assert "gastroenteritis" in vals and ("t2dm" in vals or "pyelonephritis" in vals)

    # pending result surfaced
    assert any(st in (SlotStatus.PENDING, SlotStatus.CONFLICT)
               for st in [s.slots["pending_results"].status])

    # medication reconciliation flagged the dropped insulin + meropenem
    stopped = {c.drug for c in s.med_changes if c.status == "STOPPED"}
    assert "LANTUS" in stopped and "MEROMAC" in stopped
    assert all(c.flag for c in s.med_changes if c.status in ("ADDED", "STOPPED", "CHANGED"))

    # a critical-omission safety flag was raised for insulin
    assert any("insulin" in (f.get("note", "").lower()) for f in s.interactions_flagged)

    # name/age never fabricated — demographics has only what's documented (weight) or is MISSING
    demo = s.slots["demographics"]
    assert demo.value is None or "kg" in demo.value.lower()


def test_no_documents_is_handled(tmp_path):
    cfg = load_config()
    cfg.patients_dir = tmp_path  # empty
    cfg.runs_dir = tmp_path
    res = run_discharge("does_not_exist", cfg=cfg)
    assert not res.ok and "no source documents" in (res.error or "")
