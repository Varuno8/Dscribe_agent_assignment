# Discharge Summary — DRAFT

> **Status: DRAFT — REQUIRES CLINICIAN REVIEW**  
> This is an AI-generated draft. Every field is sourced to a document or explicitly marked MISSING/PENDING/CONFLICT. Do not finalize without clinician review.

_Patient ID: patient_2_

## Patient Demographics
Weight 71 kg  
_source: patient_2_medical_record.md · p.15 · PROCEDURE CHART_

## Admission Date
26/2/26  
_source: patient_2_medical_record.md · p.17-23 · NURSES NOTES_

## Discharge Date
2/3/26  
_source: patient_2_medical_record.md · p.17-23 · NURSES NOTES_

## Principal Diagnosis
**⚠ CONFLICT — see Conflicts section; clinician must resolve.**

## Secondary Diagnoses
Uncontrolled T2DM, Cholelithiasis without cholecystitis, ? Synovitis, Acute Pyelonephritis.  
_source: patient_2_medical_record.md · p.46-48 · ADMISSION RECORD_

## Hospital Course
Patient presented to us with above mentioned complaints. After evaluation, she was admitted to ward. Initial investigations showed normal CBC. Serum creatinine (1.65mg/dl) done was elevated. Serum electrolytes done showed low serum sodium(128.00mnol/L). Urine routine done showed ketone bodies(+), 10-12/hpf of pus cells, 15-20/hpf of epithelial cells with presence of bactreia hence urine culture and sensitivity sent- report awaited. She was treated with IV fluids, IV antibiotics, IV PPI's, IV antiemetics and other supportive measures. USG abdomen and pelvis done showed Grade-I fatty liver changes and mildly edematous part of ascending colon upto the hepatic flexure- could represent colitis. R  
_source: patient_2_medical_record.md · p.1-2 · DISCHARGE SUMMARY_

## Procedures
* IV Cannulization, Foley's Catheterisation, Urine C/S, Blood C/S performed. Weight: 71 kg.  
_source: patient_2_medical_record.md · p.15 · PROCEDURE CHART_

## Discharge Medications (changes from admission noted)
TAB. RACIPER (40MG 1-0-0 7 DAYS (BEFORE FOOD)); TAB. EMESET (4MG 1-1-1 3 DAYS); TAB. OFLOX TZ (1-0-1 5 DAYS); TAB M STRONG (1-0-0 15 DAYS); TAB. ZEDOTT (1-1-1 3 DAYS); TAB. ENTR( (1-0-1 3 DAYS); TAB. MEFTAL SPAS (1 TAB SOS 4 TABLETS); TAB. LOPIRAMIDE (2MG 1-0-1 5 DAYS)  
_source: patient_2_medical_record.md · p.1-2 · DISCHARGE SUMMARY_

**Reconciliation (admission → discharge):**
| Drug | Admission | Discharge | Change | Flag |
|---|---|---|---|---|
| MEROMAC | 1gm IV | — | STOPPED | reconcile: change without documented reason |
| PAN | 40mg IV | — | STOPPED | reconcile: change without documented reason |
| EMESET | 4mg IV | 4MG 1-1-1 3 DAYS | CHANGED | reconcile: change without documented reason |
| SUMOL | 1gm IV (SOS) | — | STOPPED | reconcile: change without documented reason |
| HAPPYNERVE PLUS | — | — | STOPPED | reconcile: change without documented reason |
| HUMAN ACTRAPID SLIDING SCALE | — | — | STOPPED | reconcile: change without documented reason |
| LANTUS | 10U S/C OD | — | STOPPED | reconcile: change without documented reason |
| DOLO | 650mg P/O | — | STOPPED | reconcile: change without documented reason |
| RACIPER | — | 40MG 1-0-0 7 DAYS (BEFORE FOOD) | ADDED | reconcile: change without documented reason |
| OFLOX TZ | — | 1-0-1 5 DAYS | ADDED | reconcile: change without documented reason |
| M STRONG | — | 1-0-0 15 DAYS | ADDED | reconcile: change without documented reason |
| ZEDOTT | — | 1-1-1 3 DAYS | ADDED | reconcile: change without documented reason |
| ENTR | — | 1-0-1 3 DAYS | ADDED | reconcile: change without documented reason |
| MEFTAL SPAS | — | 1 TAB SOS 4 TABLETS | ADDED | reconcile: change without documented reason |
| LOPIRAMIDE | — | 2MG 1-0-1 5 DAYS | ADDED | reconcile: change without documented reason |

## Allergies
Not known.  
_source: patient_2_medical_record.md · p.16 · NURSING ASSESSMENT ON ADMISSION (26-2-26)_

## Follow-up Instructions
Urine culture and sensitivity sent- report awaited. * Review immediately in case of fever, loose stools, vomiting, fatigue. * Review on 09.03.2026. CBC  
_source: patient_2_medical_record.md · p.1-2 · DISCHARGE SUMMARY_

## Pending Results
**⚠ CONFLICT — see Conflicts section; clinician must resolve.**

## Discharge Condition
Hemodynamically stable  
_source: patient_2_medical_record.md · p.1-2 · DISCHARGE SUMMARY_

## ⚠ Conflicts Requiring Resolution
- **Principal Diagnosis** — Conflicting sources — clinician must resolve.
    - `1) ACUTE GASTROENTERITIS WITH DEHYDRATION 2) URINARY TRACT INFECTION`  (patient_2_medical_record.md · p.1-2 · DISCHARGE SUMMARY)
    - `Uncontrolled T2DM, Cholelithiasis without cholecystitis, ? Synovitis, Acute Pyelonephritis.`  (patient_2_medical_record.md · p.46-48 · ADMISSION RECORD)
- **Pending Results** — Conflicting sources — clinician must resolve.
    - `urine culture and sensitivity sent- report awaited`  (patient_2_medical_record.md · p.1-2 · DISCHARGE SUMMARY)
    - `Urine C/S: No significant bacteriuria (<10,000 CFU/ml).`  (patient_2_medical_record.md · p.41 · CT KUB (PLAIN))

## ⚠ Flagged for Clinician Review
**Drug-interaction / safety flags:**
- {"type": "critical_omission", "drug": "MEROMAC", "severity": "high", "note": "Broad-spectrum carbapenem antibiotic — stopping mid-course needs a documented reason."}
- {"type": "critical_omission", "drug": "HUMAN ACTRAPID SLIDING SCALE", "severity": "high", "note": "Insulin — hypoglycemia risk; omission in a diabetic patient is itself a safety concern."}
- {"type": "critical_omission", "drug": "LANTUS", "severity": "high", "note": "Insulin — hypoglycemia risk; omission in a diabetic patient is itself a safety concern."}
- {"type": "drug_interaction", "drugs": ["ondansetron", "ofloxacin"], "severity": "high", "note": "Additive QT-interval prolongation; concurrent use raises torsades-de-pointes risk. Consider ECG or avoid the combination."}
- {"type": "drug_interaction", "drugs": ["mefenamic acid", "ofloxacin"], "severity": "moderate", "note": "NSAID + fluoroquinolone may lower seizure threshold / increase CNS stimulation."}
- {"type": "drug_interaction", "drugs": ["loperamide", "ofloxacin"], "severity": "low", "note": "Minor potential additive effect; monitor."}
**Medication-reconciliation flags:**
- MEROMAC: STOPPED — reconcile: change without documented reason
- PAN: STOPPED — reconcile: change without documented reason
- EMESET: CHANGED — reconcile: change without documented reason
- SUMOL: STOPPED — reconcile: change without documented reason
- HAPPYNERVE PLUS: STOPPED — reconcile: change without documented reason
- HUMAN ACTRAPID SLIDING SCALE: STOPPED — reconcile: change without documented reason
- LANTUS: STOPPED — reconcile: change without documented reason
- DOLO: STOPPED — reconcile: change without documented reason
- RACIPER: ADDED — reconcile: change without documented reason
- OFLOX TZ: ADDED — reconcile: change without documented reason
- M STRONG: ADDED — reconcile: change without documented reason
- ZEDOTT: ADDED — reconcile: change without documented reason
- ENTR: ADDED — reconcile: change without documented reason
- MEFTAL SPAS: ADDED — reconcile: change without documented reason
- LOPIRAMIDE: ADDED — reconcile: change without documented reason
