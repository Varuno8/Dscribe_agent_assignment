"""Load and cache the authored harness files; assemble the per-step system prompt from
the system prompt + agent.md + the ONE skill relevant to the current sub-goal (token control).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_HARNESS = Path(__file__).resolve().parent


@lru_cache(maxsize=None)
def _read(rel: str) -> str:
    p = _HARNESS / rel
    return p.read_text(encoding="utf-8") if p.exists() else ""


def load_system_prompt() -> str:
    return _read("system_prompt.md") or "You produce a discharge-summary DRAFT; never invent facts."


def load_agent_md() -> str:
    return _read("agent.md")


def select_skill(skill_name: str) -> str:
    return _read(f"skills/{skill_name}.md")


def assemble_system_prompt(skill_name: str) -> str:
    parts = [load_system_prompt(), load_agent_md(), select_skill(skill_name)]
    return "\n\n---\n\n".join(p for p in parts if p)
