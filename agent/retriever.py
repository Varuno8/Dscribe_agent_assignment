"""Selects the document context handed to the decider each step.

Initial pass (nothing sourced yet): the whole record, so the agent can ground a broad first
extraction. After that: only the sections relevant to the current sub-goal (keyword-ranked from
the EvidenceIndex) plus a list of every section title — so each step stays within a token budget
and the agent genuinely "decides what to read" (its read_section / search_docs steps do real
work, visible in the trace). The records here are small, but this is what makes the loop scale.
"""
from __future__ import annotations

from ingest.evidence import EvidenceIndex
from schema.discharge import SlotStatus


class Retriever:
    def __init__(self, evidence: EvidenceIndex):
        self.evidence = evidence

    def context_for(self, subgoal, wm, *, compact: bool) -> str:
        cap = 14000 if compact else 40000
        sourced = sum(1 for s in wm.slots.values()
                      if s.status in (SlotStatus.FILLED, SlotStatus.PENDING, SlotStatus.CONFLICT))
        if sourced == 0:
            return self.evidence.full_text(cap)   # initial broad pass

        query = f"{getattr(subgoal, 'slot', '') or ''} {getattr(subgoal, 'description', '') or ''}"
        hits = self.evidence.search(query, k=6)
        body = "\n\n".join(f"### {u.label()}\n{u.text}" for u in hits)[:cap]
        titles = "\n".join(f"- {t}" for t in self.evidence.titles())
        return (f"(showing the sections relevant to '{getattr(subgoal, 'slot', None) or 'review'}'; "
                f"open any other with read_section)\n\n{body}\n\n"
                f"## All document sections:\n{titles}")
