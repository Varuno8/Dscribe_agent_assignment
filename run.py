"""CLI entrypoint.

    python run.py --patient patient_2 [--verbose]

Produces runs/<run_id>/{draft.md, draft.json, trace.jsonl, flags.json}.
"""
from __future__ import annotations

import argparse
import sys

from agent.loop import run_discharge
from schema.discharge import SlotStatus


def main() -> int:
    ap = argparse.ArgumentParser(description="Discharge Summary Agent")
    ap.add_argument("--patient", required=True, help="patient id (folder under data/patients/)")
    ap.add_argument("--verbose", action="store_true", help="print each step's reasoning/action/result")
    args = ap.parse_args()

    res = run_discharge(args.patient, verbose=args.verbose)
    if not res.ok:
        print(f"ERROR: {res.error}")
        return 1

    s = res.summary
    counts: dict[str, int] = {}
    for slot in s.slots.values():
        counts[slot.status.value] = counts.get(slot.status.value, 0) + 1

    print("\n" + "=" * 64)
    print(f"Run {res.run_id} — DRAFT complete (clinician review required)")
    print("=" * 64)
    print("Slots:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print(f"Conflicts flagged       : {len(s.conflicts)}")
    print(f"Medication changes       : {sum(1 for c in s.med_changes if c.flag)} flagged "
          f"/ {len(s.med_changes)} total")
    print(f"Safety/interaction flags : {len(s.interactions_flagged)}")
    print(f"Verifier review findings : {len(s.review_findings)}")
    print(f"\nDraft  : {res.draft_path}")
    print(f"JSON   : {res.draft_path.replace('draft.md', 'draft.json')}")
    print(f"Trace  : {res.trace_path}")
    print(f"Flags  : {res.trace_path.replace('trace.jsonl', 'flags.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
