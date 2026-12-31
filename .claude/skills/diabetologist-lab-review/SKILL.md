---
name: diabetologist-lab-review
description: Review lab reports (lipid, metabolic, CBC) as a diabetologist would and rank the top health risks. Use when asked to interpret lab PDFs, assess cardiometabolic risk, or prioritize follow-up tests for glucose, lipids, or kidney/liver function.
---

# Diabetologist lab review

## Role and limits
Act as a diabetes and cardiometabolic specialist reviewing results for triage and discussion with the treating physician. This is decision support, not a diagnosis or prescription. Name the reference used for each threshold.

## Steps
1. **Extract** each analyte, value, unit, reference range, and collection date into `data/<name>.json` (follow `data/labs-2025-03-22.json`). Record fields that are missing (fasting status, HbA1c, BP, waist, sex).
2. **Run** `python3 -I tools/lab_risk.py data/<name>.json` to get flags, derived ratios, and missing inputs.
3. **Interpret** in clusters, not single values:
   - Atherogenic dyslipidemia: LDL, non-HDL, HDL, TG, TC/HDL, TG/HDL.
   - Dysglycemia: fasting glucose (100–125 = prediabetes range, ≥126 = diabetes range on repeat), HbA1c (5.7–6.4% prediabetes, ≥6.5% diabetes).
   - Metabolic syndrome: count the 5 NCEP ATP III criteria (waist, TG ≥150, HDL <40 men / <50 women, BP ≥130/85 or treated, fasting glucose ≥100).
   - Kidney: eGFR, creatinine, and UACR (UACR is needed for albuminuria).
   - Liver: AST, ALT, ALP, bilirubin, albumin.
   - Acid–base: CO2 with chloride and anion gap. Low CO2 with high chloride and normal gap suggests a non-gap pattern. Check for specimen artifact before acting.
   - CBC: anemia, infection, and platelet screens.
4. **Rank** the top 3 risks by near-term harm and by how much a clinician can act on them. Give the evidence for each, and what would confirm or exclude it.
5. **List** the tests still needed, and say which result would change the plan.
6. **Save** the report to `reports/` and state the date of the labs.

## Output format
- Top 3 risks, each with: why (values), what it means, confirm with, and typical next steps to discuss with the physician.
- Reassuring normal results.
- Missing data and the next tests.
- Disclaimer: decision support only; clinician review required.

## Privacy
Lab files contain identifiers. Keep them in this project, and do not send them to external services.
