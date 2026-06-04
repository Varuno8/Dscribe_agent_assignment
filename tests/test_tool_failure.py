from pathlib import Path

from core.config import load_config
from tools import drug_interaction


def test_drug_interaction_finds_qt_pair():
    cfg = load_config()
    out = drug_interaction.lookup(["TAB EMESET", "TAB OFLOX TZ"], cfg.seed_dir)
    pairs = {tuple(sorted(i["drugs"])) for i in out["interactions"]}
    assert ("ofloxacin", "ondansetron") in pairs


def test_simulated_failure_raises_for_retry_layer():
    cfg = load_config()
    try:
        drug_interaction.lookup(["X"], cfg.seed_dir, simulate_failure=True)
        assert False, "should have raised"
    except TimeoutError:
        pass  # the retry/fallback wrapper turns this into ok=False, never a crash


def test_high_risk_note_for_insulin():
    cfg = load_config()
    note = drug_interaction.high_risk_note("INJ LANTUS", cfg.seed_dir)
    assert note and "hypoglycemia" in note.lower()
