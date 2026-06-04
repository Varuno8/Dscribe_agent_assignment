"""Evidence units and a lightweight keyword index over a patient's documents.

An EvidenceUnit is one source section (e.g. "PAGE 1 - 2: DISCHARGE SUMMARY"). Its
.ref() produces a patient_doc EvidenceRef — the only kind the gate accepts as a source.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from schema.discharge import EvidenceRef


@dataclass
class EvidenceUnit:
    doc: str
    section_title: str
    page_range: Optional[str]
    text: str

    def label(self) -> str:
        return f"p.{self.page_range}: {self.section_title}" if self.page_range else self.section_title

    def ref(self, snippet: str = "", confidence: float = 0.9) -> EvidenceRef:
        snip = (snippet or self.text).strip()
        return EvidenceRef(
            source_kind="patient_doc",
            doc=self.doc,
            page_range=self.page_range,
            section_title=self.section_title,
            snippet=snip[:600],
            confidence=confidence,
        )


def _tokens(s: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", s.lower()) if len(t) > 2}


@dataclass
class EvidenceIndex:
    units: list[EvidenceUnit] = field(default_factory=list)

    def titles(self) -> list[str]:
        return [u.label() for u in self.units]

    def get(self, key: str) -> list[EvidenceUnit]:
        """Match by section-title substring or by page range."""
        k = (key or "").strip().lower()
        if not k:
            return []
        out = [u for u in self.units if k in u.section_title.lower()]
        if not out:
            out = [u for u in self.units if u.page_range and k in u.page_range.lower()]
        return out

    def search(self, query: str, k: int = 4) -> list[EvidenceUnit]:
        q = _tokens(query)
        if not q:
            return self.units[:k]
        scored: list[tuple[float, EvidenceUnit]] = []
        for u in self.units:
            hay = _tokens(u.section_title + " " + u.text)
            overlap = len(q & hay)
            if query.lower() in u.text.lower():
                overlap += 3
            if overlap:
                scored.append((overlap, u))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [u for _, u in scored[:k]]

    def full_text(self, max_chars: int = 60000) -> str:
        parts = [f"### {u.label()}\n{u.text}" for u in self.units]
        return "\n\n".join(parts)[:max_chars]
