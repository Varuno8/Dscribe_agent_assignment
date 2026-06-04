"""Final no-fabrication pass — an independent check that every FILLED value is supported
by its cited source text. Uses a cheap structural check, escalated to an LLM verdict when a
client is available. Anything unsupported is demoted to NEEDS_REVIEW by the controller.
"""
from __future__ import annotations

import re

from pydantic import BaseModel, Field

from core.config import Config
from ingest.evidence import EvidenceIndex
from schema.discharge import DischargeSummary, SlotStatus


class VFinding(BaseModel):
    slot: str
    supported: bool
    reason: str = ""


class VReport(BaseModel):
    findings: list[VFinding] = Field(default_factory=list)


def _tokens(s: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", (s or "").lower()) if len(t) > 2}


def _cited_text(slot, evidence: EvidenceIndex) -> str:
    texts = []
    for ev in slot.provenance:
        for u in evidence.get(ev.section_title or ev.page_range or ""):
            # include the section title + page range: some values (e.g. a date) live in the header
            texts.append(f"{u.section_title} {u.page_range or ''}\n{u.text}")
    return "\n".join(texts)


def _structurally_supported(slot, evidence: EvidenceIndex) -> bool:
    src = _cited_text(slot, evidence)
    if not src:
        return False
    val = (slot.value or "").strip()
    if not val:
        return False
    src_l = src.lower()
    # direct substring handles dates / short / exactly-quoted values
    if val.lower() in src_l:
        return True
    # No invented numbers or dates: EVERY numeric/date token in the value must appear in the
    # cited text. A fabricated dose/date/lab value is caught here even if the words overlap.
    nums = re.findall(r"\d[\d.:/+-]*\d|\d", val)
    if any(n not in src_l for n in nums):
        return False
    vt = _tokens(val)
    if not vt:
        return bool(nums)   # value was only numbers, and all of them are present
    # And a strong majority (≥2/3) of the word tokens must appear (was ≥1/3 — too lax).
    overlap = len(vt & _tokens(src))
    return overlap >= max(1, (2 * len(vt)) // 3)


def no_fabrication_pass(client, cfg: Config, summary: DischargeSummary, evidence: EvidenceIndex) -> VReport:
    filled = [(n, s) for n, s in summary.slots.items() if s.status == SlotStatus.FILLED]
    if not filled:
        return VReport()

    if client is None or not getattr(client, "available", False):
        findings = []
        for n, s in filled:
            if not _structurally_supported(s, evidence):
                findings.append(VFinding(slot=n, supported=False,
                                         reason="value not found in cited section (structural check)"))
        return VReport(findings=findings)

    payload_lines = []
    for n, s in filled:
        payload_lines.append(f"SLOT={n}\nVALUE={s.value}\nCITED_SOURCE_TEXT:\n{_cited_text(s, evidence)[:1500]}\n---")
    system = ("You are a clinical-safety verifier. For each SLOT, decide whether VALUE is directly "
              "stated in, or unambiguously inferable from, CITED_SOURCE_TEXT. Mark supported=false if "
              "the value is not actually supported by the cited text (possible fabrication). Be strict.")
    try:
        report = client.generate_structured(system, "\n".join(payload_lines), VReport)
        return report  # type: ignore[return-value]
    except Exception:
        # fall back to structural check on failure (never crash finalize)
        findings = [VFinding(slot=n, supported=False, reason="verifier unavailable; structural check failed")
                    for n, s in filled if not _structurally_supported(s, evidence)]
        return VReport(findings=findings)
