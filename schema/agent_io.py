"""Agent I/O schemas. AgentAction / ActionInputs / ProposedWrite are used directly as
Gemini `response_schema`, so they stay concrete (no free-form dicts in the model's output).
ToolResult / TraceStep / RunResult are internal.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from schema.discharge import DischargeSummary, EvidenceRef

ActionKind = Literal[
    "read_section",
    "search_docs",
    "expand_abbreviation",
    "lookup_lab_range",
    "propose_slot_value",
    "check_conflicts",
    "reconcile_medications",
    "check_drug_interactions",
    "escalate",
    "finalize",
]


class ProposedWrite(BaseModel):
    slot: str
    value: str
    # FILLED/PENDING are the meaningful hints; MISSING/CONFLICT are accepted (some models emit them)
    # so one stray value doesn't fail-parse the whole action — the controller drops non-sourcing ones.
    status_hint: Literal["FILLED", "PENDING", "MISSING", "CONFLICT"] = "FILLED"
    evidence: list[EvidenceRef] = Field(default_factory=list)


class ActionInputs(BaseModel):
    """Concrete, typed inputs for any action. Fill only the fields relevant to `kind`."""
    # read_section / search_docs
    doc: Optional[str] = None
    section_title: Optional[str] = None
    page_range: Optional[str] = None
    query: Optional[str] = None
    # propose_slot_value (propose several at once when grounded)
    writes: list[ProposedWrite] = Field(default_factory=list)
    # reconcile_medications  ("DRUG | dose route freq" strings)
    admission_meds: list[str] = Field(default_factory=list)
    discharge_meds: list[str] = Field(default_factory=list)
    # interpretation lookups (reference only)
    abbreviation: Optional[str] = None
    lab_test: Optional[str] = None
    # check_drug_interactions
    drugs: list[str] = Field(default_factory=list)
    # escalate
    reason: Optional[str] = None
    severity: Optional[Literal["low", "medium", "high"]] = None


class AgentAction(BaseModel):
    reasoning: str = Field(description="Why this action now; recorded verbatim in the trace.")
    kind: ActionKind
    target_slot: Optional[str] = None
    inputs: ActionInputs = Field(default_factory=ActionInputs)


class ToolResult(BaseModel):
    ok: bool = True
    error: Optional[str] = None
    output: str = ""
    proposed_slot_writes: list[ProposedWrite] = Field(default_factory=list)
    has_interactions: bool = False
    interactions: list[dict] = Field(default_factory=list)
    attempts: int = 1
    method: str = "primary"  # primary | fallback | degraded

    @classmethod
    def failure(cls, error: Any, **kw: Any) -> "ToolResult":
        return cls(ok=False, error=str(error), **kw)

    def summary(self) -> dict:
        return {
            "ok": self.ok,
            "error": self.error,
            "output": (self.output[:400] if self.output else ""),
            "writes": [{"slot": w.slot, "value": (w.value or "")[:120], "status": w.status_hint,
                        "evidence": [e.cite() for e in w.evidence]} for w in self.proposed_slot_writes],
            "has_interactions": self.has_interactions,
            "attempts": self.attempts,
            "method": self.method,
        }


class TraceStep(BaseModel):
    ts: str
    step: int
    reasoning: str
    action_kind: str
    inputs: dict = Field(default_factory=dict)
    result: dict = Field(default_factory=dict)
    next_decision: str = ""


@dataclass
class RunResult:
    ok: bool
    run_id: str
    error: Optional[str] = None
    summary: Optional[DischargeSummary] = None
    draft_path: Optional[str] = None
    trace_path: Optional[str] = None

    @classmethod
    def error_result(cls, run_id: str, error: str) -> "RunResult":
        return cls(ok=False, run_id=run_id, error=error)
