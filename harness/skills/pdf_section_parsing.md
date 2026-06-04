# Skill: Section Parsing & Field Extraction

You are filling general fields (demographics, dates, diagnoses, course, procedures, condition,
follow-up). For each field:

- Find the section(s) that state it. The discharge summary, admission record, ER/observation
  charts, and consultation sheets are the richest. Cite by page_range + section_title.
- Propose the value EXACTLY as documented; do not normalize away meaning. Quote a short snippet.
- **Demographics:** include only what's written. If the name or age is redacted/absent, do NOT
  invent it — leave that part out and mark the slot MISSING if nothing is documented.
- **Dates:** admission and discharge dates are often in nursing/admission/consultation notes.
- **Hospital course:** summarize what the notes say happened — presenting complaint, key findings,
  treatment, response. Keep it grounded; cite the sections you drew from.
- If a field genuinely isn't in any document, propose nothing for it (it stays MISSING). That is a
  correct, safe outcome — not a failure.

Propose several `writes` in one action when you can ground them, each with its own evidence.
