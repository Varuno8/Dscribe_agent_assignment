"""Tool registry + an import-time audit. The audit is a small guarantee that the
clinical safety tools exist and are callable, and that the gate is the only writer of
slot values (a grep-style check enforced in tests). This mirrors the 'code refuses to
start if the contract is violated' idea.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from tools import drug_interaction, escalate


@dataclass(frozen=True)
class ToolSpec:
    name: str
    kind: str       # read | interpret | safety
    fn: Callable
    description: str


REGISTRY: dict[str, ToolSpec] = {
    "drug_interaction.lookup": ToolSpec(
        "drug_interaction.lookup", "safety", drug_interaction.lookup,
        "Mock interaction check over the discharge medication set."),
    "escalate.flag": ToolSpec(
        "escalate.flag", "safety", escalate.flag,
        "Flag a conflict/med-change/safety concern for clinician review."),
}


def _audit() -> None:
    for name, spec in REGISTRY.items():
        if not callable(spec.fn):  # pragma: no cover
            raise RuntimeError(f"tool registry audit failed: {name} is not callable")


_audit()
