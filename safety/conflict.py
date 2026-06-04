"""Conflict detection. When a new proposed value disagrees with an already-FILLED slot,
we keep BOTH candidates (each with its provenance) and flip the slot to CONFLICT. There
is no arbitration path — the agent never picks a side; the clinician resolves it.
"""
from __future__ import annotations

import re

from core.slots import spec
from safety import gate
from schema.agent_io import ProposedWrite
from schema.discharge import Conflict, ConflictOption, EvidenceRef, Slot, SlotStatus


def _norm(v: str | None) -> str:
    # case/whitespace/punctuation-insensitive so trivial formatting differences
    # ("Weight: 71 kg" vs "Weight 71 kg") are NOT treated as a clinical conflict
    s = re.sub(r"[^a-z0-9 ]", " ", (v or "").strip().lower())
    return re.sub(r"\s+", " ", s).strip()


def would_conflict(slots: dict[str, Slot], slot_name: str, new_value: str) -> bool:
    slot = slots.get(slot_name)
    if slot is None or slot.status not in (SlotStatus.FILLED, SlotStatus.PENDING):
        return False
    if slot.value is None:
        return False
    a, b = _norm(slot.value), _norm(new_value)
    if a == b:
        return False
    # one value subsuming the other is a phrasing difference (e.g. "diagnosis A" vs
    # "1) diagnosis A 2) diagnosis B"), not a clinical disagreement — don't flag it
    if a and b and (a in b or b in a):
        return False
    return True


def record(
    slots: dict[str, Slot],
    conflicts: list[Conflict],
    slot_name: str,
    new_value: str,
    new_evidence: list[EvidenceRef],
) -> Conflict:
    """Record a conflict between the slot's current value and `new_value`; keep both."""
    slot = slots.setdefault(slot_name, Slot(name=slot_name))
    existing = next((c for c in conflicts if c.slot == slot_name), None)
    if existing is None:
        existing = Conflict(slot=slot_name, options=[])
        # seed with the value already in the slot
        if slot.value:
            existing.options.append(ConflictOption(
                value=slot.value,
                evidence=slot.provenance[0] if slot.provenance else EvidenceRef(),
            ))
        conflicts.append(existing)

    if not any(_norm(o.value) == _norm(new_value) for o in existing.options):
        existing.options.append(ConflictOption(
            value=new_value,
            evidence=new_evidence[0] if new_evidence else EvidenceRef(),
        ))

    slot.status = SlotStatus.CONFLICT
    slot.note = "Conflicting sources — clinician must resolve."
    return existing


def record_candidates(
    slots: dict[str, Slot],
    conflicts: list[Conflict],
    slot_name: str,
    options: list[tuple[str, EvidenceRef]],
) -> Conflict | None:
    """Record a conflict from a pre-gathered list of (value, evidence) options — the entry
    point for the PROACTIVE sweep (safety/claim_map.py), independent of decider behavior.
    Idempotent: merges into any existing conflict for the slot, de-duping by normalized value,
    and seeds the value already in the slot. Needs ≥2 distinct options; otherwise a no-op.
    """
    distinct: list[tuple[str, EvidenceRef]] = []
    for value, ev in options:
        if value and value.strip() and not any(_norm(value) == _norm(v) for v, _ in distinct):
            distinct.append((value, ev))
    if len(distinct) < 2:
        return None

    slot = slots.setdefault(slot_name, Slot(name=slot_name))
    existing = next((c for c in conflicts if c.slot == slot_name), None)
    if existing is None:
        existing = Conflict(slot=slot_name, options=[])
        conflicts.append(existing)
    # seed with the value already sitting in the slot (e.g. a single decider fill)
    if slot.value and not any(_norm(o.value) == _norm(slot.value) for o in existing.options):
        existing.options.append(ConflictOption(
            value=slot.value, evidence=slot.provenance[0] if slot.provenance else EvidenceRef()))
    for value, ev in distinct:
        if not any(_norm(o.value) == _norm(value) for o in existing.options):
            existing.options.append(ConflictOption(value=value, evidence=ev))

    slot.status = SlotStatus.CONFLICT
    slot.note = "Conflicting sources — clinician must resolve."
    return existing


def _same_source(pw: ProposedWrite, slot: Slot) -> bool:
    """True if the new write cites the SAME document section already backing the slot — the
    same fact re-phrased, not a cross-source disagreement."""
    new_sec = (pw.evidence[0].section_title if pw.evidence else "") or ""
    cur_sec = (slot.provenance[0].section_title if slot.provenance else "") or ""
    return bool(new_sec) and bool(cur_sec) and new_sec.strip().lower() == cur_sec.strip().lower()


def apply(slots: dict[str, Slot], conflicts: list[Conflict], pw: ProposedWrite) -> str:
    """The single entry point for landing a proposed write. Decides—using the slot's kind—
    whether to fill it (via the evidence gate), record a cross-source CONFLICT (keeping both),
    or skip it. Returns one of: 'filled' | 'conflict' | 'skipped' | 'needs_review'.
    """
    slot = slots.get(pw.slot)
    if slot is not None and slot.status in (SlotStatus.FILLED, SlotStatus.PENDING):
        sp = spec(pw.slot)
        # same source re-phrasing, or a narrative/aggregate slot → keep the first sourced value
        if _same_source(pw, slot) or (sp is not None and not sp.conflict_meaningful):
            return "skipped"
        if would_conflict(slots, pw.slot, pw.value):
            record(slots, conflicts, pw.slot, pw.value, pw.evidence)
            return "conflict"
        return "skipped"  # different source but subsumes → not a real disagreement
    # unfilled / missing / needs-review → write through the gate (which enforces evidence)
    try:
        gate.write_slot(slots, pw.slot, pw.value, pw.evidence, status_hint=pw.status_hint)
        return "filled"
    except gate.UnsourcedWriteError as e:
        gate.mark(slots, pw.slot, SlotStatus.NEEDS_REVIEW, str(e))
        return "needs_review"
