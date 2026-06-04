"""Episodic memory = the readable run trace. Append-only JSONL with an advisory file
lock; append() never raises (a failed trace write must not crash the agent). This file
is BOTH the deliverable observability trace AND what the no-progress breaker reads.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import fcntl  # POSIX
except Exception:  # pragma: no cover
    fcntl = None  # type: ignore

from schema.agent_io import TraceStep


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class EpisodicTrace:
    def __init__(self, run_dir: Path):
        self.run_dir = run_dir
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.run_dir / "trace.jsonl"
        self._rows: list[dict] = []

    def _append(self, row: dict) -> None:
        self._rows.append(row)
        try:
            line = json.dumps(row, ensure_ascii=False)
            with open(self.path, "a", encoding="utf-8") as fh:
                if fcntl is not None:
                    try:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
                    except Exception:
                        pass
                fh.write(line + "\n")
                fh.flush()
                if fcntl is not None:
                    try:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                    except Exception:
                        pass
        except Exception as e:  # never crash on a trace write
            print(f"[trace] write failed: {e}")

    def step(self, step: int, reasoning: str, action_kind: str,
             inputs: dict, result: dict, next_decision: str = "") -> None:
        row = TraceStep(ts=_now(), step=step, reasoning=reasoning, action_kind=action_kind,
                        inputs=inputs, result=result, next_decision=next_decision).model_dump()
        self._append(row)

    def note(self, message: str) -> None:
        self._append({"ts": _now(), "type": "note", "message": message})

    def last(self) -> dict | None:
        return self._rows[-1] if self._rows else None

    def recent_summary(self, n: int = 4) -> str:
        rows = [r for r in self._rows if "action_kind" in r][-n:]
        if not rows:
            return ""
        out = ["## Recent steps (for loop hygiene — avoid repeating these):"]
        for r in rows:
            res = r.get("result", {})
            out.append(f"- step {r['step']}: {r['action_kind']} -> "
                       f"ok={res.get('ok')} {res.get('error') or res.get('output','')[:80]}")
        return "\n".join(out)


class TimedAttempt:
    """Context manager that records elapsed time + outcome of a tool call."""
    def __init__(self) -> None:
        self.elapsed = 0.0
        self.ok = True
        self.error: str | None = None
        self._t0 = 0.0

    def __enter__(self) -> "TimedAttempt":
        self._t0 = time.time()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.elapsed = time.time() - self._t0
        if exc is not None:
            self.ok = False
            self.error = str(exc)
        return False  # do not suppress
