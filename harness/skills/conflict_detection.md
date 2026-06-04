# Skill: Conflict Detection

Source notes often disagree. Your duty is to surface disagreement, never to arbitrate it.

- A **diagnosis** may differ between the discharge summary and the admission/consultation record
  (e.g. the discharge summary names one condition while the working diagnosis throughout the stay
  is another). Propose BOTH values for the slot — the system records a CONFLICT and keeps both with
  their sources.
- **Past history** may differ between documents.
- **Lab values** (sodium, creatinine, HbA1c, etc.) may be measured several times or reported
  differently across documents. If they map to the same slot, propose each — do not reconcile.
- When you propose a value that disagrees with one already recorded, that is expected: the system
  flips the slot to CONFLICT and keeps both. Add a brief `escalate` if the conflict is clinically
  important (e.g. conflicting principal diagnosis).

Never choose the "more likely" option, never average, never drop one side. Both go to the clinician.
