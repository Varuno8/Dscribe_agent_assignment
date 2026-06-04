"""Candidate values extracted from the documents, grouped per slot.

A Candidate pairs a value with the real EvidenceUnit it was read from, so its `.ref()`
is always a gate-valid `patient_doc` EvidenceRef — the extractor can never produce an
unsourced value. A CandidateSet groups the candidates for one slot and is the input both
to slot-filling and to the proactive conflict sweep (safety/claim_map.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ingest.evidence import EvidenceUnit
from schema.discharge import EvidenceRef


def norm(v: str | None) -> str:
    """Case/whitespace/punctuation-insensitive key, so trivial formatting differences are
    treated as the same value. Mirrors safety.conflict._norm so dedup is consistent."""
    s = re.sub(r"[^a-z0-9 ]", " ", (v or "").strip().lower())
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class Candidate:
    slot: str
    value: str
    unit: EvidenceUnit
    field_label: str = ""          # the structural label it was read under (e.g. "DIAGNOSIS")
    status_hint: str = "FILLED"    # FILLED | PENDING
    confidence: float = 0.85

    def ref(self) -> EvidenceRef:
        return self.unit.ref(self.value, self.confidence)

    @property
    def source_key(self) -> str:
        """Identifies the SOURCE section — two candidates with the same source_key are the
        same fact re-read, not a cross-source disagreement."""
        return (self.unit.section_title or self.unit.page_range or self.unit.doc or "").strip().lower()


@dataclass
class CandidateSet:
    slot: str
    items: list[Candidate] = field(default_factory=list)

    def add(self, c: Candidate) -> None:
        if c.value and c.value.strip():
            self.items.append(c)

    def __bool__(self) -> bool:
        return bool(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def best(self) -> Candidate | None:
        """The single highest-confidence candidate (for filling a slot from one source)."""
        return max(self.items, key=lambda c: c.confidence, default=None)

    def distinct_by_value(self) -> list[Candidate]:
        """Candidates with distinct normalized values, highest-confidence first."""
        seen: set[str] = set()
        out: list[Candidate] = []
        for c in sorted(self.items, key=lambda c: -c.confidence):
            k = norm(c.value)
            if k and k not in seen:
                seen.add(k)
                out.append(c)
        return out

    def cross_source(self) -> list[Candidate]:
        """Distinct values from DIFFERENT sources, dropping any value that is subsumed by a
        longer one (a phrasing difference, not a clash). This is the conflict-detection input."""
        distinct = self.distinct_by_value()
        out: list[Candidate] = []
        for c in distinct:
            nc = norm(c.value)
            if any(nc != norm(o.value) and nc in norm(o.value) for o in distinct):
                continue   # subsumed by another candidate's value
            out.append(c)
        # collapse to one candidate per source (keep the highest-confidence per source_key)
        by_src: dict[str, Candidate] = {}
        for c in out:
            if c.source_key not in by_src:
                by_src[c.source_key] = c
        return list(by_src.values())
