import os
from pathlib import Path

import pytest

from app.parser import NoResultsError, parse_text

# Synthetic text in the same layout pypdf produces for these reports (duplicated range text included).
SAMPLE = """
Results
LIPID PANEL
Collected on Mar 22, 2025 8:48 AM
DOB: 1/3/1972
Cholesterol
Normal range: 100 - 199 mg/dL
100100 199199
205High
Triglycerides
Normal range: 0 - 149 mg/dL
00 149149
124
HDL Cholesterol
Normal value: >39 mg/dL
Value
36
Low
LDLc Calc (NIH)
Normal range: 0 - 99 mg/dL
00 9999
146High
Glucose
Normal range: 70 - 99 mg/dL
7070 9999
108High
Carbon Dioxide
Normal range: 20 - 29 mmol/L
2020 2929
19 Low
Neutrophils
Normal value: Not Estab. %
Value
47
"""


def test_parses_values_units_ranges_and_flags():
    r = parse_text(SAMPLE)
    assert r["collected"] == "2025-03-22"
    assert r["dob"] == "1972-01-03"
    by_name = {a["name"]: a for a in r["analytes"]}

    chol = by_name["Cholesterol"]
    assert (chol["value"], chol["unit"], chol["low"], chol["high"], chol["flag"]) == (205, "mg/dL", 100, 199, "High")
    assert chol["key"] == "total_cholesterol"

    assert by_name["Triglycerides"]["value"] == 124 and by_name["Triglycerides"]["flag"] == ""

    hdl = by_name["HDL Cholesterol"]
    assert hdl["value"] == 36 and hdl["low"] == 39 and hdl["flag"] == "Low"

    assert by_name["Carbon Dioxide"]["value"] == 19 and by_name["Carbon Dioxide"]["flag"] == "Low"
    assert by_name["Glucose"]["key"] == "glucose"


def test_unmapped_and_qualitative_entries():
    r = parse_text(SAMPLE)
    by_name = {a["name"]: a for a in r["analytes"]}
    assert by_name["Neutrophils"]["key"] is None
    assert by_name["Neutrophils"]["value"] == 47


def test_flag_computed_when_report_has_none():
    text = "Glucose\nNormal range: 70 - 99 mg/dL\n70 70 99 99\n120\nCollected on Mar 22, 2025 8:48 AM"
    entry = parse_text(text)["analytes"][0]
    assert entry["flag"] == "High"


def test_no_results_raises():
    with pytest.raises(NoResultsError):
        parse_text("Nothing useful here")


REAL_DIR = os.environ.get("LAB_PDF_DIR")


@pytest.mark.skipif(not REAL_DIR, reason="set LAB_PDF_DIR to a folder with the lab PDFs")
def test_real_pdfs_extract_expected_key_values():
    from app.parser import extract_text
    expected = {"lipid.pdf": {"ldl": 146, "hdl": 36, "total_cholesterol": 205},
                "metabolic.pdf": {"glucose": 108, "co2": 19},
                "cbc-report.pdf": {"hemoglobin": 14.0, "wbc": 5.4}}
    for name, values in expected.items():
        r = parse_text(extract_text((Path(REAL_DIR) / name).read_bytes()))
        keyed = {a["key"]: a["value"] for a in r["analytes"] if a["key"]}
        for k, v in values.items():
            assert keyed.get(k) == v, (name, k)
