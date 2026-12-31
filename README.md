# Lab Risk Review

Upload lab report PDFs and get the top health risks and observations on the same page.

## Run the app
```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py
```
Open http://127.0.0.1:5050, choose one or more lab PDFs, optionally add sex, smoking status, HbA1c, waist, and blood pressure, then click **Analyze reports**.

## Privacy
- PDFs are read in memory and are not saved.
- Saved analyses (lab values, age, optional measurements) are written to `instance/analyses/` on this computer. Delete an analysis from its page.
- Nothing is sent to external services.

## Tests
```
.venv/bin/python -m pytest -q
LAB_PDF_DIR=/path/to/pdfs .venv/bin/python -m pytest -q   # also checks real PDFs
```

## Layout
- `app/parser.py` extracts analytes from the report text.
- `app/rules.py` applies thresholds and produces risks, observations, and suggested tests.
- `app/__init__.py` Flask routes and upload handling; `app/store.py` JSON storage.
- `app/templates/`, `app/static/` the pages.
- `tools/lab_risk.py` command-line version for the JSON data in `data/`.
- `.claude/skills/diabetologist-lab-review/SKILL.md` review procedure for the assistant.
- `reports/` the written assessment from the first review.

## Limits
- Parsing targets the MyChart/Labcorp layout. Other lab layouts may need parser changes; unrecognized files are reported and skipped.
- The 10-year cardiovascular risk score is not calculated yet. It needs blood pressure, smoking status, and sex, and the race-specific equations should be checked before adding it.
- This is decision support. It does not replace a physician's review.
