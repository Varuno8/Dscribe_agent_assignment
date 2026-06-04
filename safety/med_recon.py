"""Deterministic medication reconciliation.

The diff between admission and discharge medication lists is computed in pure Python,
NOT by the LLM. The model's only job is to extract the two lists ("DRUG | dose" strings,
each value still evidence-gated upstream); classification of ADDED / STOPPED / CHANGED /
UNCHANGED and the "change with no documented reason" flag are deterministic here, so a
change can never be silently resolved.
"""
from __future__ import annotations

import re

from schema.discharge import MedChange

_FORM_PREFIXES = (
    "TABLET", "TABS", "TAB", "INJECTION", "INJ", "CAPSULE", "CAPS", "CAP",
    "SYRUP", "SYP", "IV", "T.", "INJ.", "TAB.", "CAP.", "INF",
)


def _norm_name(raw: str) -> str:
    s = raw.upper().strip()
    s = re.sub(r"[().,]", " ", s)
    tokens = [t for t in s.split() if t]
    while tokens and tokens[0] in _FORM_PREFIXES:
        tokens.pop(0)
    return " ".join(tokens).strip()


def parse_med(entry: str) -> tuple[str, str]:
    """'INJ LANTUS | 10U SC OD' -> ('LANTUS', '10U SC OD'). Tolerant of missing dose."""
    if "|" in entry:
        name, _, dose = entry.partition("|")
    else:
        # try to split a trailing dose off the name
        m = re.match(r"^(.*?)(\d.*)$", entry.strip())
        if m and _norm_name(m.group(1)):
            name, dose = m.group(1), m.group(2)
        else:
            name, dose = entry, ""
    return _norm_name(name), dose.strip()


def _ratio(a: str, b: str) -> float:
    try:
        from rapidfuzz import fuzz
        return float(fuzz.token_sort_ratio(a, b))
    except Exception:
        # fallback: crude containment / equality if rapidfuzz is unavailable
        if not a or not b:
            return 0.0
        if a == b:
            return 100.0
        return 90.0 if (a in b or b in a) else 0.0


def diff(admission: list[str], discharge: list[str], *, match_threshold: float = 82.0) -> list[MedChange]:
    adm = [parse_med(x) for x in admission if x and x.strip()]
    dis = [parse_med(x) for x in discharge if x and x.strip()]
    used_dis: set[int] = set()
    changes: list[MedChange] = []

    for adm_name, adm_dose in adm:
        best_i, best_r = -1, 0.0
        for i, (dis_name, _) in enumerate(dis):
            if i in used_dis:
                continue
            r = _ratio(adm_name, dis_name)
            if r > best_r:
                best_i, best_r = i, r
        if best_i >= 0 and best_r >= match_threshold:
            used_dis.add(best_i)
            dis_name, dis_dose = dis[best_i]
            same_dose = _norm_dose(adm_dose) == _norm_dose(dis_dose)
            changes.append(MedChange(
                drug=adm_name,
                admission_dose=adm_dose or None,
                discharge_dose=dis_dose or None,
                status="UNCHANGED" if same_dose else "CHANGED",
            ))
        else:
            changes.append(MedChange(
                drug=adm_name, admission_dose=adm_dose or None, discharge_dose=None, status="STOPPED",
            ))

    for i, (dis_name, dis_dose) in enumerate(dis):
        if i not in used_dis:
            changes.append(MedChange(
                drug=dis_name, admission_dose=None, discharge_dose=dis_dose or None, status="ADDED",
            ))

    # Flag every add/stop/change that has no documented reason (none are documented in the
    # bare lists -> all flagged; conservative-by-design so a change is never silently dropped).
    for ch in changes:
        if ch.status in ("ADDED", "STOPPED", "CHANGED") and not ch.documented_reason:
            ch.flag = "reconcile: change without documented reason"
    return changes


def _norm_dose(d: str) -> str:
    return re.sub(r"\s+", " ", (d or "").upper().replace("MG", " MG")).strip()
