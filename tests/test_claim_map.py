"""Proactive conflict detection (safety/claim_map.py) — the structural guarantee for #6.

The decisive case: a decider proposes ONLY one diagnosis (the reactive path would never see a
conflict). The ClaimMap must still flip the slot to CONFLICT from the documents alone.
"""
from pathlib import Path

from core import extraction
from core.slots import REQUIRED_SLOTS
from ingest import loader
from safety import gate
from safety.claim_map import ClaimMap
from schema.discharge import Slot, SlotStatus

FIX = Path(__file__).parent / "fixtures"


def _fresh_slots():
    return {n: Slot(name=n) for n in REQUIRED_SLOTS}


def test_claim_map_flips_singly_filled_slot_to_conflict():
    ev = loader.load(FIX / "mini_patient")
    cands = extraction.extract_candidates(ev)
    slots, conflicts = _fresh_slots(), []

    # simulate a decider that sourced ONLY the discharge-summary diagnosis
    xs = cands["principal_diagnosis"].cross_source()
    one = next(c for c in xs if "gastroenteritis" in c.value.lower())
    gate.write_slot(slots, "principal_diagnosis", one.value, [one.ref()])
    assert slots["principal_diagnosis"].status == SlotStatus.FILLED  # no conflict seen yet

    flagged = ClaimMap(cands).apply(slots, conflicts)

    assert "principal_diagnosis" in flagged
    assert slots["principal_diagnosis"].status == SlotStatus.CONFLICT
    conf = next(c for c in conflicts if c.slot == "principal_diagnosis")
    vals = " ".join(o.value.lower() for o in conf.options)
    assert len(conf.options) >= 2 and "gastroenteritis" in vals and "t2dm" in vals


def test_claim_map_is_idempotent_and_quiet_when_no_conflict():
    ev = loader.load(FIX / "mini_patient")
    cands = extraction.extract_candidates(ev)
    slots, conflicts = _fresh_slots(), []

    first = ClaimMap(cands).apply(slots, conflicts)
    n_after_first = len(conflicts)
    second = ClaimMap(cands).apply(slots, conflicts)

    assert first == second
    assert len(conflicts) == n_after_first         # no duplicate conflicts on re-run
    # a single-source slot (allergies has one documented value) is NOT flagged
    assert "allergies" not in first
