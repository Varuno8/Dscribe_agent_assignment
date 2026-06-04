"""Generic, structural candidate extraction — the single deterministic reader.

NO patient-specific or clinical-fact literals. Every matcher keys off DOCUMENT STRUCTURE
(section titles, bold sub-labels, markdown tables, date tokens) and the slot registry, so the
same code works on any patient that follows the source-note conventions. The only domain
vocabulary used is generic structural/lab phrasing (e.g. a date format, the word "awaited",
a microbiology result cue) — never a specific diagnosis, drug, or value.

Every Candidate carries the EvidenceUnit it was read from, so its `.ref()` is a gate-valid
`patient_doc` EvidenceRef: the extractor structurally cannot emit an unsourced value.
"""
from __future__ import annotations

import re

from core.candidates import Candidate, CandidateSet
from core.slots import REQUIRED_SLOTS
from ingest.evidence import EvidenceIndex, EvidenceUnit

# ---- label vocabularies (structural field names, not clinical facts) -------------------
# The principal diagnosis is taken ONLY from the two canonical sources (the discharge summary
# and the admission/case record) — never from radiology "Impression", echo "Diagnosis", or an
# ER working note, which are modality findings, not the principal diagnosis.
_PRINCIPAL_DISCHARGE_LABELS = ["discharge diagnosis", "final diagnosis", "diagnosis"]
_PRINCIPAL_ADMISSION_LABELS = ["final diagnosis", "principal diagnosis", "provisional diagnosis",
                               "diagnosis"]
_CONDITION_LABELS = ["condition at discharge", "condition on discharge", "discharge condition",
                     "status at discharge"]
_COURSE_LABELS = ["course in the hospital", "course in hospital", "hospital course",
                  "clinical course"]
_FOLLOWUP_LABELS = ["follow-up instructions", "follow up instructions", "advice on discharge",
                    "discharge advice", "follow up", "follow-up"]
_ALLERGY_LABELS = ["allergies", "known allergies", "drug allergies", "allergy"]

# section-TYPE cues (structural document kinds, not patient facts)
_DISCHARGE_SECTION = ("discharge summary",)
_ADMISSION_SECTION = ("admission record", "case record", "consultation", "case sheet")
_DRUGCHART_SECTION = ("drug chart", "medication chart", "medications administered")
_PROCEDURE_SECTION = ("procedure",)

# generic cues
_AWAITED_RE = re.compile(r"\b(awaited|pending|to follow|result follows)\b", re.IGNORECASE)
_RESULT_CUE_RE = re.compile(
    r"\b(no growth|no significant|sterile|grew\b|growth of|cfu|culture (?:positive|negative)|"
    r"positive for|negative for|resulted)\b", re.IGNORECASE)
_DATE_RE = re.compile(r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}")
_ADMIT_CUE = re.compile(r"admit|admission|received|doa|date of admission", re.IGNORECASE)
_DISCHARGE_CUE = re.compile(r"discharg|dod|date of discharge", re.IGNORECASE)
_BOUNDARY_RE = re.compile(r"\n\s*(\*\*[^*\n]+\*\*|#{1,3}\s|[A-Z][A-Z /]{4,}:)")


def _title_is(unit: EvidenceUnit, cues: tuple[str, ...]) -> bool:
    t = (unit.section_title or "").lower()
    return any(c in t for c in cues)


def _value_after_label(text: str, label: str) -> str:
    """Capture the value after a bold/plain `LABEL:` up to the next structural boundary
    (next bold sub-label, markdown header, or ALL-CAPS label line). Handles single-line and
    numbered multi-line values alike."""
    m = re.search(r"\*{0,2}\s*" + re.escape(label) + r"\s*\*{0,2}\s*:\s*\*{0,2}", text, re.IGNORECASE)
    if not m:
        return ""
    rest = text[m.end():]
    b = _BOUNDARY_RE.search(rest)
    if b:
        rest = rest[:b.start()]
    val = re.sub(r"\s+", " ", rest).strip(" *:-\n\t")
    return val


def _line_after_label(text: str, label: str) -> str:
    """Capture only the rest of the SAME line after `LABEL:` — for single-fact fields where a
    block capture would bleed into the following bullet/field."""
    m = re.search(r"\*{0,2}\s*" + re.escape(label) + r"\s*\*{0,2}\s*:\s*\*{0,2}\s*(.+)",
                  text, re.IGNORECASE)
    return re.sub(r"\s+", " ", m.group(1)).strip(" *:-\t") if m else ""


def _first_label_value(unit: EvidenceUnit, labels: list[str], *, line: bool = False) -> tuple[str, str]:
    """Return (label, value) for the first label (in priority order) present in this unit.
    `line=True` captures only the single line after the label (no block bleed)."""
    pick = _line_after_label if line else _value_after_label
    for lab in labels:
        v = pick(unit.text, lab)
        if v:
            return lab, v
    return "", ""


def _sentences(text: str) -> list[str]:
    """Split into clause-sized units on sentence punctuation and line breaks, so a cue inside a
    long paragraph yields a tight value (not the whole paragraph)."""
    return [p for p in re.split(r"(?<=[.;])\s+|\n+", text) if p and p.strip()]


def _parse_md_table(text: str) -> list[list[str]]:
    """Return data rows (list of cells) of any markdown table whose first data cell is a row
    number — the discharge medication-advice table convention."""
    rows: list[list[str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) >= 5 and cells[0].isdigit():
            rows.append(cells)
    return rows


def _discharge_med_pairs(evidence: EvidenceIndex) -> list[tuple[str, str]]:
    """(name, dose-string) for each row of the discharge advice table."""
    for u in evidence.units:
        if not _title_is(u, _DISCHARGE_SECTION):
            continue
        pairs: list[tuple[str, str]] = []
        for cells in _parse_md_table(u.text):
            name = cells[1]
            rest = " ".join(c for c in cells[2:] if c)
            if name:
                pairs.append((name, rest))
        if pairs:
            return pairs
    return []


def _admission_med_lines(evidence: EvidenceIndex) -> list[str]:
    """Inpatient/admission drug-chart lines (INJ/TAB/CAP/SYP/INF ...)."""
    out: list[str] = []
    for u in evidence.units:
        if not _title_is(u, _DRUGCHART_SECTION):
            continue
        for line in u.text.splitlines():
            m = re.match(r"^\s*\*?\s*((?:INJ|TAB|CAP|SYP|INF|T)\b.*)$", line.strip(), re.IGNORECASE)
            if m:
                out.append(m.group(1).strip())
    return out


def extract_medications(evidence: EvidenceIndex) -> tuple[list[str], list[str]]:
    """(admission_meds, discharge_meds) as 'DRUG | dose' strings for med reconciliation."""
    discharge = [f"{n} | {d}" for n, d in _discharge_med_pairs(evidence)]
    admission = _admission_med_lines(evidence)
    return admission, discharge


# ---- per-slot extraction ----------------------------------------------------------------
def _add_labelled(cs: CandidateSet, evidence: EvidenceIndex, labels: list[str],
                  *, only=None, skip=None, conf: float = 0.85) -> None:
    for u in evidence.units:
        if only is not None and not _title_is(u, only):
            continue
        if skip is not None and _title_is(u, skip):
            continue
        lab, val = _first_label_value(u, labels)
        if val:
            cs.add(Candidate(cs.slot, val[:700], u, field_label=lab, confidence=conf))


_TEST_CUE_RE = re.compile(r"\b(culture|c/s|sensitivity|biopsy|histopath|report)\b", re.IGNORECASE)
_TESTNAME_RE = re.compile(
    r"\b(?:urine|blood|sputum|csf|stool|wound)?\s*(?:culture|c/s|sensitivity|biopsy|histopath)\b",
    re.IGNORECASE)


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("*", " ")).strip(" -:|")


def _focus_awaited(s: str) -> str:
    """Trim a long sentence to the test-name → 'awaited' clause for a tidy PENDING value."""
    aw = _AWAITED_RE.search(s)
    tn = _TESTNAME_RE.search(s)
    if aw and tn and tn.start() <= aw.start():
        return _clean(s[tn.start():aw.end()])
    if aw:
        return _clean(s[max(0, aw.start() - 60):aw.end()])
    return _clean(s)


def _diagnosis_candidates(sets: dict[str, CandidateSet], evidence: EvidenceIndex) -> None:
    """Principal/secondary diagnoses from the two canonical sources only. Cross-source values
    (discharge-summary diagnosis vs admission final diagnosis) become a CONFLICT downstream."""
    pr, sec = sets["principal_diagnosis"], sets["secondary_diagnoses"]
    for u in evidence.units:
        if _title_is(u, _DISCHARGE_SECTION):
            _, v = _first_label_value(u, _PRINCIPAL_DISCHARGE_LABELS)   # may be a numbered block
            if v:
                pr.add(Candidate("principal_diagnosis", v[:300], u, "discharge-diagnosis", confidence=0.9))
        elif _title_is(u, _ADMISSION_SECTION):
            lab, v = _first_label_value(u, _PRINCIPAL_ADMISSION_LABELS, line=True)   # single line
            if v:
                pr.add(Candidate("principal_diagnosis", v[:300], u, lab, confidence=0.85))
                sec.add(Candidate("secondary_diagnoses", v[:300], u, lab, confidence=0.8))


def _extract_pending(cs: CandidateSet, evidence: EvidenceIndex) -> None:
    """A test stated 'awaited/pending' is PENDING; the SAME kind of test stated with a concrete
    result elsewhere is a RESULTED candidate — the two from different sources are a pending-vs-
    resulted CONFLICT. Captured at sentence granularity and gated on a test cue to avoid noise."""
    for u in evidence.units:
        for sent in _sentences(u.text):
            low = sent.lower()
            has_test = bool(_TEST_CUE_RE.search(low))
            if _AWAITED_RE.search(low) and has_test:
                cs.add(Candidate(cs.slot, _focus_awaited(sent)[:200], u, field_label="awaited",
                                 status_hint="PENDING", confidence=0.8))
            elif has_test and _RESULT_CUE_RE.search(low):
                cs.add(Candidate(cs.slot, _clean(sent)[:200], u, field_label="resulted",
                                 status_hint="FILLED", confidence=0.75))


def _extract_dates(cs_adm: CandidateSet, cs_dis: CandidateSet, evidence: EvidenceIndex) -> None:
    for u in evidence.units:
        # date carried in a section header, e.g. "... ON ADMISSION (26-2-26)"
        tm = _DATE_RE.search(u.section_title or "")
        if tm and _ADMIT_CUE.search(u.section_title or ""):
            cs_adm.add(Candidate(cs_adm.slot, tm.group(0), u, field_label="title-date", confidence=0.7))
        for line in u.text.splitlines():
            if not _DATE_RE.search(line):
                continue
            d = _DATE_RE.search(line).group(0)
            if _ADMIT_CUE.search(line):
                cs_adm.add(Candidate(cs_adm.slot, d, u, field_label="admit-line", confidence=0.8))
            if _DISCHARGE_CUE.search(line):
                cs_dis.add(Candidate(cs_dis.slot, d, u, field_label="discharge-line", confidence=0.8))


def _extract_demographics(cs: CandidateSet, evidence: EvidenceIndex) -> None:
    for u in evidence.units:
        parts: list[str] = []
        wt = re.search(r"(\d{2,3})\s*kg\b", u.text, re.IGNORECASE)
        if wt:
            parts.append(f"Weight {wt.group(1)} kg")
        age = re.search(r"\bage\s*[:\-]?\s*(\d{1,3})\b", u.text, re.IGNORECASE)
        if age:
            parts.append(f"Age {age.group(1)}")
        sex = re.search(r"\bsex\s*[:\-]?\s*(male|female|m|f)\b", u.text, re.IGNORECASE)
        if sex:
            parts.append(f"Sex {sex.group(1)}")
        if parts:
            cs.add(Candidate(cs.slot, ", ".join(parts), u, field_label="demographics", confidence=0.7))


def extract_candidates(evidence: EvidenceIndex) -> dict[str, CandidateSet]:
    """Build a CandidateSet for every required slot from document structure alone."""
    sets: dict[str, CandidateSet] = {name: CandidateSet(name) for name in REQUIRED_SLOTS}

    # diagnoses: principal/secondary from the two canonical sources only (discharge vs admission)
    _diagnosis_candidates(sets, evidence)

    _add_labelled(sets["discharge_condition"], evidence, _CONDITION_LABELS)
    _add_labelled(sets["hospital_course"], evidence, _COURSE_LABELS)
    _add_labelled(sets["follow_up_instructions"], evidence, _FOLLOWUP_LABELS)
    _add_labelled(sets["allergies"], evidence, _ALLERGY_LABELS)

    # procedures: the text of a procedure-chart section
    for u in evidence.units:
        if _title_is(u, _PROCEDURE_SECTION):
            sets["procedures"].add(Candidate("procedures", u.text[:300], u,
                                             field_label="procedure-chart", confidence=0.8))

    # discharge medications: rendered from the advice table
    pairs = _discharge_med_pairs(evidence)
    if pairs:
        val = "; ".join(f"{n} ({d})" if d else n for n, d in pairs)
        for u in evidence.units:
            if _title_is(u, _DISCHARGE_SECTION):
                sets["discharge_medications"].add(
                    Candidate("discharge_medications", val[:600], u, field_label="med-table", confidence=0.85))
                break

    _extract_pending(sets["pending_results"], evidence)
    _extract_dates(sets["admission_date"], sets["discharge_date"], evidence)
    _extract_demographics(sets["demographics"], evidence)
    return sets
