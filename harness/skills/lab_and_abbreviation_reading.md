# Skill: Labs, Pending Results & Abbreviations

These notes are dense with abbreviations and lab values across multiple time points.

- Use `expand_abbreviation` to interpret shorthand (e.g. K/C/O = known case of, C/O = complains of,
  B/L NVBS = bilateral normal vesicular breath sounds, GRBS = glucose random blood sugar, SOS = as
  needed, 1-0-1 = morning-noon-night dosing). This is REFERENCE ONLY — it helps you read, it is
  NEVER the source of a patient value.
- Use `lookup_lab_range` to judge whether a value is high/low — again, reference only.
- **The same lab may appear with different values at different times or in different documents**
  (e.g. sodium or creatinine measured more than once). If documents disagree on the value that
  belongs in a single slot, propose them as separate values so the system records a CONFLICT —
  do not average or pick.
- **Pending results:** if a document says a result is "awaited", "report awaited", "sent", or
  "pending", record it under `pending_results` with status_hint=PENDING. If another document shows
  that same result later came back, that's a conflict between pending and resulted — flag it.
