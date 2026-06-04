from safety import med_recon


def _by_drug(changes):
    return {c.drug: c for c in changes}


def test_stopped_added_unchanged_changed():
    admission = ["INJ LANTUS | 10U SC OD", "INJ MEROMAC | 1gm IV", "INJ PAN | 40mg IV",
                 "INJ EMESET | 4mg IV"]
    discharge = ["TAB RACIPER | 40MG", "TAB EMESET | 4MG", "TAB OFLOX TZ | 1-0-1"]
    changes = med_recon.diff(admission, discharge)
    d = _by_drug(changes)

    assert d["LANTUS"].status == "STOPPED"          # insulin dropped at discharge
    assert d["MEROMAC"].status == "STOPPED"         # meropenem dropped
    assert d["EMESET"].status == "CHANGED"          # continued but IV -> oral (route change flagged)
    assert "OFLOX TZ" in d and d["OFLOX TZ"].status == "ADDED"


def test_truly_unchanged_med():
    changes = med_recon.diff(["TAB DOLO | 650mg"], ["TAB DOLO | 650MG"])
    assert changes[0].status == "UNCHANGED"
    assert changes[0].flag is None


def test_changes_without_reason_are_flagged():
    changes = med_recon.diff(["INJ LANTUS | 10U"], [])
    assert changes[0].status == "STOPPED"
    assert changes[0].flag and "without documented reason" in changes[0].flag


def test_dose_change_detected():
    changes = med_recon.diff(["TAB DOLO | 500mg"], ["TAB DOLO | 650mg"])
    d = _by_drug(changes)
    assert d["DOLO"].status == "CHANGED"
    assert d["DOLO"].flag


def test_parse_med_handles_missing_dose():
    name, dose = med_recon.parse_med("TAB M STRONG")
    assert name == "M STRONG"
    assert dose == ""
