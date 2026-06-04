"""MOCK 'flag for clinician review' action. Appends a structured record to
runs/<run_id>/flags.json. Never raises — a failed flag write must not crash the run,
but the flag also lives in the trace, so it is never lost.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def flag(run_dir: Path, record: dict) -> dict:
    entry = {"ts": datetime.now(timezone.utc).isoformat(), **record}
    try:
        run_dir.mkdir(parents=True, exist_ok=True)
        path = run_dir / "flags.json"
        existing: list = []
        if path.exists():
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                existing = []
        existing.append(entry)
        path.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as e:  # pragma: no cover
        print(f"[escalate] flag write failed: {e}")
    return entry


def dump(run_dir: Path) -> list:
    path = run_dir / "flags.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []
