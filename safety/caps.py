"""Loop control: the no-progress breaker. The hard step cap is the `for step in
range(STEP_CAP)` in the controller; this tracks whether the case state is still changing.
"""
from __future__ import annotations


class NoProgressBreaker:
    def __init__(self, limit: int):
        self.limit = limit
        self._last: str | None = None
        self.count = 0

    def update(self, fingerprint: str) -> bool:
        """Feed the current state fingerprint. Returns True when the loop has stalled
        (the fingerprint hasn't changed for `limit` consecutive steps)."""
        if fingerprint == self._last:
            self.count += 1
        else:
            self.count = 0
            self._last = fingerprint
        return self.count >= self.limit

    def bump_failure(self) -> bool:
        """Count an LLM/decision failure as a non-progress step."""
        self.count += 1
        return self.count >= self.limit
