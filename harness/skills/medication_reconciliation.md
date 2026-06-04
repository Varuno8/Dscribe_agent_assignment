# Skill: Medication Reconciliation

Goal: surface how medications changed between admission and discharge — never silently resolve.

1. Extract the **admission / inpatient** medication list (drug charts, ICU charts, ER, nursing
   medication-administration notes). Format each as `"DRUG | dose route freq"`.
2. Extract the **discharge** medication list (the discharge-summary advice table). Same format.
3. First propose the `discharge_medications` slot value (the discharge list as written) with
   evidence citing the discharge section.
4. Then call `reconcile_medications` with both lists in `admission_meds` and `discharge_meds`.
   The system computes the diff deterministically (ADDED / STOPPED / CHANGED / UNCHANGED) and flags
   every change that has no documented reason.
5. Pay special attention to a **critical drug that disappears at discharge** — e.g. insulin in a
   patient with diabetes/DKA, or an antibiotic mid-course. If you see one, also `escalate` it as a
   safety concern; do not assume it was intentional.

Do not compute the diff yourself or decide a change is fine — your job is to extract the two lists
faithfully and let the reconciliation surface the changes.
