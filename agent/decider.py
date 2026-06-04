"""The Decider abstraction: given the case state and the current sub-goal, choose ONE next
AgentAction. Two implementations share one contract — the LLM decider (the real planner) and
the deterministic offline decider (the fallback) — so the controller just asks `.decide(...)`
and stays agnostic to which brain is driving.
"""
from __future__ import annotations

from typing import Protocol

from core.config import Config
from memory.longterm import LongTermMemory
from schema.agent_io import AgentAction


class Decider(Protocol):
    def decide(self, wm, subgoal, retriever) -> AgentAction:
        ...


class LLMDecider:
    """Primary brain: a real LLM picks ONE next action per step over the full action space
    (delegated to agent.orchestrator), so planning/re-planning is genuinely model-driven."""

    def __init__(self, client, cfg: Config, longterm: LongTermMemory):
        self.client = client
        self.cfg = cfg
        self.longterm = longterm

    def decide(self, wm, subgoal, retriever) -> AgentAction:
        from agent import orchestrator
        return orchestrator.choose_action(self.client, self.cfg, wm, subgoal, self.longterm, retriever)
