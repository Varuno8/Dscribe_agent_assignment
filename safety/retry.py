"""Robust tool execution: retry → fallback → structured failure. A failing tool returns
ToolResult(ok=False); the controller treats ok=False as 'no slot write happened'. Nothing
here ever raises out — the loop must not crash and must never treat a failure as success.
"""
from __future__ import annotations

import time
from typing import Callable, Optional

from schema.agent_io import ToolResult


def with_retry_fallback(
    fn: Callable[[], ToolResult],
    *,
    retries: int = 2,
    fallback: Optional[Callable[[], ToolResult]] = None,
    label: str = "tool",
) -> ToolResult:
    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            res = fn()
            res.attempts = attempt + 1
            return res
        except Exception as e:
            last_err = e
            time.sleep(0.3 * (attempt + 1))
    if fallback is not None:
        try:
            res = fallback()
            res.method = "fallback"
            res.attempts = retries + 1
            return res
        except Exception as e:
            last_err = e
    return ToolResult.failure(f"{label} failed after {retries + 1} attempts: {last_err}",
                              attempts=retries + 1, method="degraded")
