# Skill: Escalation & Finalization

Escalate (surface, never bury) and then finalize responsibly.

**Escalate** with `reason` + `severity` whenever you find:
- a drug interaction in the discharge medication set;
- a high-risk drug omitted at discharge (insulin in a diabetic, an antibiotic stopped mid-course);
- a conflict in a clinically important field (principal diagnosis, a critically abnormal lab);
- any value that looks dangerous or internally inconsistent.

**Before finalizing**, confirm:
- every required slot is FILLED, PENDING, MISSING, or CONFLICT — none silently blank;
- `discharge_medications` is set and `reconcile_medications` has run;
- `check_drug_interactions` has been run on the discharge drugs;
- all conflicts and unreasoned medication changes are recorded.

Then call `finalize`. The system writes the DRAFT, the step trace, and the flags file. The document
is never finalized as a clinical record — it goes to a clinician for review.
