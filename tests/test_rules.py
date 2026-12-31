from app.rules import evaluate, spoken_summary

LAB_VALUES = {
    "total_cholesterol": {"value": 205, "name": "Cholesterol", "flag": "High"},
    "triglycerides": {"value": 124, "name": "Triglycerides", "flag": ""},
    "hdl": {"value": 36, "name": "HDL Cholesterol", "flag": "Low"},
    "ldl": {"value": 146, "name": "LDLc Calc (NIH)", "flag": "High"},
    "non_hdl": {"value": 169, "name": "Non-HDL Chol", "flag": "High"},
    "glucose": {"value": 108, "name": "Glucose", "flag": "High"},
    "co2": {"value": 19, "name": "Carbon Dioxide", "flag": "Low"},
    "chloride": {"value": 108, "name": "Chloride", "flag": "High"},
    "anion_gap": {"value": 13.0, "name": "Anion Gap", "flag": ""},
    "egfr": {"value": 103, "name": "eGFR", "flag": ""},
    "alt": {"value": 16, "name": "ALT", "flag": ""},
    "ast": {"value": 16, "name": "AST", "flag": ""},
    "alp": {"value": 64, "name": "Alk Phosphatase", "flag": ""},
    "bilirubin": {"value": 0.3, "name": "Bili Total", "flag": ""},
    "wbc": {"value": 5.4, "name": "WBC", "flag": ""},
    "rbc": {"value": 4.6, "name": "RBC", "flag": ""},
    "hemoglobin": {"value": 14.0, "name": "Hgb", "flag": ""},
    "hematocrit": {"value": 42.5, "name": "Hct", "flag": ""},
    "mcv": {"value": 92, "name": "MCV", "flag": ""},
    "platelets": {"value": 257, "name": "Platelets", "flag": ""},
}


def _risk(result, title_start):
    return next(r for r in result["risks"] if r["title"].startswith(title_start))


def test_lab_values_give_expected_top_three_order():
    result = evaluate(LAB_VALUES, {"sex": "male"})
    titles = [r["title"] for r in result["risks"]]
    assert titles[0].startswith("Heart and stroke")
    assert titles[1].startswith("Blood sugar")
    assert titles[2].startswith("Metabolic syndrome")
    assert result["risks"][0]["status"] == "high"
    assert [r["rank"] for r in result["risks"]] == [1, 2, 3]


def test_metabolic_syndrome_counts_known_criteria_and_missing():
    result = evaluate(LAB_VALUES, {"sex": "male"})
    mets = _risk(result, "Metabolic syndrome")
    assert mets["status"] == "moderate"
    assert "2 of 5" in mets["evidence"][0]
    assert "Waist circumference" in mets["missing"]


def test_metabolic_syndrome_high_when_three_met():
    result = evaluate(LAB_VALUES, {"sex": "male", "waist_cm": 110, "sbp": 135, "dbp": 85})
    assert _risk(result, "Metabolic syndrome")["status"] == "high"


def test_hdl_cutoff_depends_on_sex():
    # HDL 45 is low for a woman (under 50) but not for a man (40 or higher).
    values = {**LAB_VALUES, "hdl": {"value": 45, "name": "HDL", "flag": ""}}
    female = evaluate(values, {"sex": "female"})
    male = evaluate(values, {"sex": "male"})
    assert any("low" in e for e in _risk(female, "Heart").get("evidence", []) if "HDL" in e)
    assert any("adequate" in e for e in _risk(male, "Heart")["evidence"] if "HDL" in e)


def test_unknown_sex_adds_note():
    result = evaluate(LAB_VALUES, {})
    assert any("Sex was not given" in n for n in result["notes"])


def test_hba1c_in_diabetes_range_is_high():
    result = evaluate(LAB_VALUES, {"sex": "male", "hba1c": 6.7})
    assert _risk(result, "Blood sugar")["status"] == "high"


def test_observations_flag_bicarbonate_and_reassure_normal_systems():
    result = evaluate(LAB_VALUES, {"sex": "male"})
    titles = {o["title"]: o["level"] for o in result["observations"]}
    assert titles["Low bicarbonate (CO2) with high chloride"] == "caution"
    assert titles["Kidney function normal"] == "ok"
    assert titles["Liver tests normal"] == "ok"
    assert titles["Blood counts normal"] == "ok"


def test_spoken_summary_covers_top_risks_and_caution_only():
    text = spoken_summary(evaluate(LAB_VALUES, {"sex": "male"}))
    assert text.startswith("Key observations")
    assert "Number 1: Heart and stroke risk from cholesterol, high concern." in text
    assert "Number 2: Blood sugar" in text
    assert "Also noted: Low bicarbonate (CO2) with high chloride." in text
    assert "Within range: kidney function normal" in text
    assert "LDLc" not in text  # raw lab names stay out of the spoken summary
    assert text.endswith("before making any changes.")


def test_suggested_tests_include_hba1c_when_absent():
    result = evaluate(LAB_VALUES, {"sex": "male"})
    assert "HbA1c" in result["suggested_tests"]
