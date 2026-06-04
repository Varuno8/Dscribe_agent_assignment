"""Render a DischargeSummary to markdown (and JSON). MISSING / PENDING / CONFLICT are
shown EXPLICITLY — never a blank, never a plausible default. Every FILLED value carries
its source citation.
"""
from __future__ import annotations

import json

from core.constants import REQUIRED_SLOTS, SLOT_LABELS
from schema.discharge import Conflict, DischargeSummary, MedChange, Slot, SlotStatus

_MISSING_LINE = "_MISSING — not found in source documents; flagged for clinician review._"


def _slot_block(slot: Slot | None) -> str:
    if slot is None or slot.status == SlotStatus.MISSING:
        return _MISSING_LINE
    if slot.status == SlotStatus.CONFLICT:
        return "**⚠ CONFLICT — see Conflicts section; clinician must resolve.**"
    cites = "; ".join(e.cite() for e in slot.provenance) or "(no citation)"
    if slot.status == SlotStatus.PENDING:
        return f"**PENDING:** {slot.value}  \n_source: {cites}_"
    if slot.status == SlotStatus.NEEDS_REVIEW:
        note = f"  \n_⚠ needs review: {slot.note}_" if slot.note else ""
        body = slot.value or "(no value)"
        return f"{body}  \n_source: {cites}_{note}"
    # FILLED
    return f"{slot.value}  \n_source: {cites}_"


def _med_table(changes: list[MedChange]) -> str:
    if not changes:
        return "_No medication reconciliation performed or no medications found._"
    rows = ["| Drug | Admission | Discharge | Change | Flag |",
            "|---|---|---|---|---|"]
    for c in changes:
        flag = c.flag or ""
        rows.append(f"| {c.drug} | {c.admission_dose or '—'} | {c.discharge_dose or '—'} "
                    f"| {c.status} | {flag} |")
    return "\n".join(rows)


def _conflicts_block(conflicts: list[Conflict]) -> str:
    if not conflicts:
        return "_None detected._"
    out: list[str] = []
    for c in conflicts:
        out.append(f"- **{SLOT_LABELS.get(c.slot, c.slot)}** — {c.note}")
        for opt in c.options:
            out.append(f"    - `{opt.value}`  ({opt.evidence.cite()})")
    return "\n".join(out)


def render(summary: DischargeSummary) -> str:
    lines: list[str] = []
    lines.append("# Discharge Summary — DRAFT")
    lines.append("")
    lines.append(f"> **Status: {summary.status}**  ")
    lines.append("> This is an AI-generated draft. Every field is sourced to a document or "
                 "explicitly marked MISSING/PENDING/CONFLICT. Do not finalize without clinician review.")
    lines.append("")
    lines.append(f"_Patient ID: {summary.patient_id}_")
    lines.append("")

    for name in REQUIRED_SLOTS:
        lines.append(f"## {SLOT_LABELS.get(name, name)}")
        if name == "discharge_medications":
            slot = summary.slots.get(name)
            if slot and slot.status not in (SlotStatus.MISSING, SlotStatus.CONFLICT) and slot.value:
                lines.append(_slot_block(slot))
                lines.append("")
            lines.append("**Reconciliation (admission → discharge):**")
            lines.append(_med_table(summary.med_changes))
        else:
            lines.append(_slot_block(summary.slots.get(name)))
        lines.append("")

    lines.append("## ⚠ Conflicts Requiring Resolution")
    lines.append(_conflicts_block(summary.conflicts))
    lines.append("")

    lines.append("## ⚠ Flagged for Clinician Review")
    if summary.interactions_flagged:
        lines.append("**Drug-interaction / safety flags:**")
        for it in summary.interactions_flagged:
            lines.append(f"- {json.dumps(it, ensure_ascii=False)}")
    med_flags = [c for c in summary.med_changes if c.flag]
    if med_flags:
        lines.append("**Medication-reconciliation flags:**")
        for c in med_flags:
            lines.append(f"- {c.drug}: {c.status} — {c.flag}")
    if summary.review_findings:
        lines.append("**Verifier findings (no-fabrication pass):**")
        for f in summary.review_findings:
            lines.append(f"- {f}")
    if not (summary.interactions_flagged or med_flags or summary.review_findings):
        lines.append("_None._")
    lines.append("")
    return "\n".join(lines)


def render_json(summary: DischargeSummary) -> str:
    return json.dumps(summary.model_dump(mode="json"), indent=2, ensure_ascii=False)
