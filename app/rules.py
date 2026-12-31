"""Risk rules: turn lab values into ranked risks and observations.

Decision support only. Thresholds: ADA (glucose, HbA1c), NCEP ATP III
(metabolic syndrome, HDL cutoffs), ACC/AHA LDL categories. Same logic as
.claude/skills/diabetologist-lab-review/SKILL.md.
"""

STATUS_RANK = {"high": 0, "moderate": 1, "low": 2, "unknown": 3}
STATUS_LABEL = {
    "high": "High concern",
    "moderate": "Moderate concern",
    "low": "Low concern",
    "unknown": "Not enough data",
}
METS_CRITERIA = [
    "Waist circumference",
    "Triglycerides 150 or higher",
    "Low HDL",
    "Blood pressure 130/85 or higher",
    "Fasting glucose 100 or higher",
]


def _val(analytes, key):
    entry = analytes.get(key)
    return entry["value"] if entry else None


def _risk(priority, title, status, summary, evidence, next_steps, missing):
    return {
        "priority": priority,
        "title": title,
        "status": status,
        "status_label": STATUS_LABEL[status],
        "summary": summary,
        "evidence": evidence,
        "next_steps": next_steps,
        "missing": missing,
    }


def evaluate(analytes: dict, profile: dict) -> dict:
    """analytes: {key: {"value": float, ...}}; profile: sex, age, smoker, hba1c, waist_cm, sbp, dbp."""
    sex = profile.get("sex")
    notes = []
    if sex is None:
        notes.append("Sex was not given: HDL was judged against the male cutoff (40 mg/dL). "
                     "The female cutoff is 50 mg/dL.")
    hdl_cut = 50 if sex == "female" else 40

    tc = _val(analytes, "total_cholesterol")
    tg = _val(analytes, "triglycerides")
    hdl = _val(analytes, "hdl")
    ldl = _val(analytes, "ldl")
    non_hdl = _val(analytes, "non_hdl")
    glucose = _val(analytes, "glucose")
    hba1c = profile.get("hba1c")
    sbp = profile.get("sbp")
    dbp = profile.get("dbp")
    waist = profile.get("waist_cm")

    low_hdl = hdl is not None and hdl < hdl_cut
    high_ldl = ldl is not None and ldl >= 130
    very_high_ldl = ldl is not None and ldl >= 160

    # Risk: atherosclerotic cardiovascular disease
    ev = []
    if ldl is not None:
        ev.append(f"LDL {ldl:g} mg/dL ({'high' if high_ldl else 'below 130'})")
    if non_hdl is not None:
        ev.append(f"Non-HDL cholesterol {non_hdl:g} mg/dL")
    if tc is not None:
        ev.append(f"Total cholesterol {tc:g} mg/dL")
    if hdl is not None:
        ev.append(f"HDL {hdl:g} mg/dL ({'low' if low_hdl else 'adequate'})")
    if tc is not None and hdl:
        ev.append(f"Total/HDL ratio {tc / hdl:.1f} (ideal under 3.5)")
    if very_high_ldl or (high_ldl and low_hdl):
        s1 = "high"
    elif high_ldl or low_hdl or (non_hdl is not None and non_hdl >= 160):
        s1 = "moderate"
    elif ldl is not None or hdl is not None:
        s1 = "low"
    else:
        s1 = "unknown"
    missing1 = []
    if sbp is None and dbp is None:
        missing1.append("Blood pressure")
    if profile.get("smoker") is None:
        missing1.append("Smoking status")
    if sex is None:
        missing1.append("Sex")
    risk_cv = _risk(
        1, "Heart and stroke risk from cholesterol", s1,
        "LDL and non-HDL cholesterol are raised and HDL is low, which together raise "
        "the chance of heart attack and stroke over the next decade."
        if s1 == "high" else
        "Cholesterol values put you at some cardiovascular risk.",
        ev,
        ["Calculate 10-year ASCVD risk (needs age, sex, blood pressure, smoking status, "
         "and diabetes status) to decide on statin therapy with a physician.",
         "Consider apolipoprotein B and Lp(a) testing.",
         "Lifestyle changes: diet, activity, weight, and no smoking."],
        missing1,
    )

    # Risk: dysglycemia (prediabetes / diabetes)
    ev = []
    if glucose is not None:
        ev.append(f"Glucose {glucose:g} mg/dL (prediabetes 100 to 125; diabetes 126 or higher)")
    if hba1c is not None:
        ev.append(f"HbA1c {hba1c:g}%")
    if (hba1c is not None and hba1c >= 6.5) or (glucose is not None and glucose >= 126):
        s2 = "high"
    elif (hba1c is not None and hba1c >= 5.7) or (glucose is not None and glucose >= 100):
        s2 = "moderate"
    elif glucose is not None or hba1c is not None:
        s2 = "low"
    else:
        s2 = "unknown"
    risk_glyc = _risk(
        2, "Blood sugar: prediabetes or type 2 diabetes", s2,
        "Blood sugar is in the prediabetes range. Diabetes can be prevented or delayed."
        if s2 == "moderate" else
        "Blood sugar is in the diabetes range and needs confirmation with a repeat test."
        if s2 == "high" else "Blood sugar is within the normal range.",
        ev,
        ["Confirm with HbA1c and a repeat fasting glucose.",
         "If HbA1c is borderline, consider an oral glucose tolerance test.",
         "Weight loss of 5 to 7% and 150 minutes of activity per week lower progression risk."],
        (["HbA1c"] if hba1c is None else [])
        + ["Fasting status of the glucose sample (not on report)"],
    )

    # Risk: metabolic syndrome
    crit = {}
    if waist is not None:
        crit["Waist circumference"] = waist >= (88 if sex == "female" else 102)
    if tg is not None:
        crit["Triglycerides 150 or higher"] = tg >= 150
    if hdl is not None:
        crit["Low HDL"] = low_hdl
    if sbp is not None or dbp is not None:
        crit["Blood pressure 130/85 or higher"] = (sbp or 0) >= 130 or (dbp or 0) >= 85
    if glucose is not None:
        crit["Fasting glucose 100 or higher"] = glucose >= 100
    met = sum(1 for v in crit.values() if v)
    not_measured = [c for c in METS_CRITERIA if c not in crit]
    if met >= 3:
        s3 = "high"
    elif met + len(not_measured) >= 3 and met >= 1:
        s3 = "moderate"
    elif crit:
        s3 = "low"
    else:
        s3 = "unknown"
    ev = [f"{met} of 5 criteria met so far"]
    ev += [f"{name}: {'met' if v else 'not met'}" for name, v in crit.items()]
    if not_measured:
        ev.append("Not yet measured: " + ", ".join(not_measured))
    risk_mets = _risk(
        3, "Metabolic syndrome (cardiometabolic cluster)", s3,
        f"{met} of 5 criteria are met so far. Three or more makes the diagnosis, "
        "and it roughly doubles cardiovascular risk.",
        ev,
        ["Measure waist circumference and blood pressure to complete the count.",
         "Treat the cluster as one plan: the same lifestyle steps address "
         "cholesterol, blood sugar, and blood pressure."],
        not_measured,
    )

    risks = sorted([risk_cv, risk_glyc, risk_mets],
                   key=lambda r: (STATUS_RANK[r["status"]], r["priority"]))
    for rank, r in enumerate(risks, 1):
        r["rank"] = rank

    observations = _observations(analytes, profile)
    tests = _suggested_tests(analytes, profile)
    return {"risks": risks, "observations": observations,
            "suggested_tests": tests, "notes": notes}


def _observations(a, profile):
    obs = []
    co2 = _val(a, "co2")
    cl = _val(a, "chloride")
    ag = _val(a, "anion_gap")
    if ag is None and None not in (_val(a, "sodium"), cl, co2):
        ag = _val(a, "sodium") - cl - co2
    if co2 is not None and co2 < 20:
        if cl is not None and cl > 106 and ag is not None and ag <= 18:
            obs.append({"level": "caution", "title": "Low bicarbonate (CO2) with high chloride",
                        "text": "This pattern (normal anion gap) can come from a delayed or underfilled "
                                "sample. Repeat the test. If it persists, a physician should review it."})
        else:
            obs.append({"level": "caution", "title": "Low bicarbonate (CO2)",
                        "text": "Repeat the test and review with a physician."})

    egfr = _val(a, "egfr")
    if egfr is not None:
        if egfr >= 60:
            obs.append({"level": "ok", "title": "Kidney function normal",
                        "text": f"eGFR {egfr:g}. Kidney damage screening also needs a urine "
                                "albumin-to-creatinine ratio, which is not in these reports."})
        else:
            obs.append({"level": "caution", "title": "Reduced kidney function",
                        "text": f"eGFR {egfr:g} is below 60. Review with a physician."})

    liver_keys = ["ast", "alt", "alp", "bilirubin"]
    if any(k in a for k in liver_keys):
        abnormal = [a[k]["name"] for k in liver_keys if k in a and a[k]["flag"]]
        if abnormal:
            obs.append({"level": "caution", "title": "Liver tests outside range",
                        "text": ", ".join(abnormal) + " are outside the reference range."})
        else:
            obs.append({"level": "ok", "title": "Liver tests normal",
                        "text": "AST, ALT, alkaline phosphatase, and bilirubin are within range."})

    cbc_keys = ["wbc", "rbc", "hemoglobin", "hematocrit", "mcv", "platelets"]
    if any(k in a for k in cbc_keys):
        abnormal = [a[k]["name"] for k in cbc_keys if k in a and a[k]["flag"]]
        if abnormal:
            obs.append({"level": "caution", "title": "Blood count outside range",
                        "text": ", ".join(abnormal) + " are outside the reference range."})
        else:
            obs.append({"level": "ok", "title": "Blood counts normal",
                        "text": "Red cells, white cells, hemoglobin, and platelets are within range."})

    tg = _val(a, "triglycerides")
    hdl = _val(a, "hdl")
    if tg is not None and hdl:
        r = tg / hdl
        if r >= 3:
            obs.append({"level": "caution", "title": "Triglyceride/HDL ratio raised",
                        "text": f"Ratio {r:.1f}. Above 3 suggests insulin resistance."})

    flagged = [e for e in a.values() if e["flag"]]
    if flagged:
        obs.append({"level": "info", "title": f"{len(flagged)} result(s) outside reference range",
                    "text": "; ".join(f"{e['name']} {e['value']:g} ({e['flag']})" for e in flagged)})
    return obs


def _suggested_tests(a, profile):
    tests = []
    if "hba1c" not in a and profile.get("hba1c") is None:
        tests.append("HbA1c")
    tests.append("Urine albumin-to-creatinine ratio")
    tests.append("Apolipoprotein B")
    tests.append("Lipoprotein(a), once in a lifetime")
    if "tsh" not in a:
        tests.append("TSH (thyroid check for cholesterol)")
    if a.get("co2", {}).get("flag"):
        tests.append("Repeat electrolytes and CO2")
    return tests


def spoken_summary(result: dict) -> str:
    """Short plain-language summary for text-to-speech: top risks, caution items, and what is normal."""
    parts = ["Key observations from your lab reports."]
    for risk in result["risks"]:
        if risk["status"] in ("high", "moderate"):
            parts.append(f"Number {risk['rank']}: {risk['title']}, {risk['status_label'].lower()}. "
                         f"{risk['summary']}")
    for o in result["observations"]:
        if o["level"] == "caution":
            parts.append(f"Also noted: {o['title']}.")
    normal = [o["title"].lower() for o in result["observations"] if o["level"] == "ok"]
    if normal:
        parts.append("Within range: " + ", ".join(normal) + ".")
    parts.append("Please review these results with your physician before making any changes.")
    return " ".join(parts)
