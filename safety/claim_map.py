"""Proactive conflict detection — the structural guarantee for hard requirement #6.

The reactive path (safety/conflict.apply) only records a conflict when a *second* write
happens to disagree with the first. That depends on the decider proposing both values. The
ClaimMap removes that dependency: it gathers ALL candidate values per single-fact slot from
across ALL document sections (via the generic extractor) and records a conflict whenever two
sources genuinely disagree — regardless of what the decider proposed, or whether an LLM ran
at all. Every option carries a real patient_doc EvidenceRef, so the gate is untouched.
"""
from __future__ import annotations

from core.candidates import CandidateSet
from core.slots import CONFLICT_MEANINGFUL
from safety import conflict


class ClaimMap:
    def __init__(self, candidates: dict[str, CandidateSet]):
        self.candidates = candidates or {}

    def digest(self) -> str:
        """A compact, human/LLM-readable summary of competing claims (for the trace + prompts)."""
        lines: list[str] = []
        for slot_name, cs in self.candidates.items():
            xs = cs.cross_source()
            if len(xs) >= 2:
                opts = " | ".join(f"{c.value[:60]} [{c.unit.section_title}]" for c in xs)
                lines.append(f"- {slot_name}: {opts}")
        return "\n".join(lines)

    def apply(self, slots, conflicts) -> list[str]:
        """Record a CONFLICT for every single-fact slot with ≥2 disagreeing sources.
        Returns the list of slot names flagged. Idempotent (safe to call more than once)."""
        flagged: list[str] = []
        for slot_name, cs in self.candidates.items():
            if slot_name not in CONFLICT_MEANINGFUL:
                continue
            xs = cs.cross_source()
            if len(xs) >= 2:
                conflict.record_candidates(
                    slots, conflicts, slot_name, [(c.value, c.ref()) for c in xs])
                flagged.append(slot_name)
        return flagged
