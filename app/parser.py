"""Extract lab results from text-based lab report PDFs (MyChart / Labcorp layout).

Each result block in these PDFs looks like:
    <Analyte name>
    Normal range: <low> - <high> <unit>      (or "Normal value: >39 mg/dL")
    <range repeated, e.g. "100100 199199">   (pypdf duplicates range text)
    <value>[High|Low]                        (or "Value" then "<value>" then "Low")
"""
import re
from datetime import datetime
from io import BytesIO

from pypdf import PdfReader

# Analyte name on the report -> standard key used by the rules.
NAME_MAP = {
    "Cholesterol": "total_cholesterol",
    "Triglycerides": "triglycerides",
    "HDL Cholesterol": "hdl",
    "LDLc Calc (NIH)": "ldl",
    "Non-HDL Chol": "non_hdl",
    "VLDLc Calc": "vldl",
    "Glucose": "glucose",
    "BUN": "bun",
    "Creat": "creatinine",
    "eGFR": "egfr",
    "Sodium": "sodium",
    "Potassium": "potassium",
    "Chloride": "chloride",
    "Carbon Dioxide": "co2",
    "Anion Gap": "anion_gap",
    "Calcium": "calcium",
    "Albumin": "albumin",
    "Bili Total": "bilirubin",
    "Alk Phosphatase": "alp",
    "AST": "ast",
    "ALT": "alt",
    "WBC": "wbc",
    "RBC": "rbc",
    "Hgb": "hemoglobin",
    "Hct": "hematocrit",
    "MCV": "mcv",
    "Platelets": "platelets",
    "Hemoglobin A1c": "hba1c",
    "Hemoglobin A1C": "hba1c",
    "HbA1c": "hba1c",
}

_NUM = r"-?\d+(?:\.\d+)?"
_VALUE = re.compile(rf"^({_NUM})\s*(High|Low|Critical)?$", re.IGNORECASE)
_RANGE = re.compile(rf"^Normal range:\s*({_NUM})\s*-\s*({_NUM})\s*(.*)$")
_THRESHOLD = re.compile(rf"^Normal value:\s*([<>])\s*=?\s*({_NUM})\s*(.*)$")
_NORMAL_LINE = re.compile(r"^Normal (range|value):")
_COLLECTED = re.compile(r"Collected on\s+([A-Za-z]{3} \d{1,2}, \d{4})")
_DOB = re.compile(r"DOB:\s*(\d{1,2}/\d{1,2}/\d{4})")


class NoResultsError(ValueError):
    """Raised when a PDF is readable but contains no recognizable lab results."""


def extract_text(data: bytes) -> str:
    reader = PdfReader(BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _computed_flag(value, low, high):
    if low is not None and value < low:
        return "Low"
    if high is not None and value > high:
        return "High"
    return ""


def parse_text(text: str) -> dict:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    collected = dob = None
    for ln in lines:
        if collected is None and (m := _COLLECTED.search(ln)):
            collected = datetime.strptime(m.group(1), "%b %d, %Y").date().isoformat()
        if dob is None and (m := _DOB.search(ln)):
            dob = datetime.strptime(m.group(1), "%m/%d/%Y").date().isoformat()

    analytes = []
    for k, ln in enumerate(lines):
        if k == 0 or not _NORMAL_LINE.match(ln):
            continue
        name = lines[k - 1]
        if _NORMAL_LINE.match(name) or name.lower() == "value":
            continue

        low = high = None
        unit = ""
        if m := _RANGE.match(ln):
            low, high, unit = float(m.group(1)), float(m.group(2)), m.group(3).strip()
        elif m := _THRESHOLD.match(ln):
            unit = m.group(3).strip()
            if m.group(1) == ">":
                low = float(m.group(2))
            else:
                high = float(m.group(2))

        value, flag = None, ""
        for j in range(k + 1, min(k + 7, len(lines))):
            if _NORMAL_LINE.match(lines[j]):
                break
            if m := _VALUE.match(lines[j]):
                value = float(m.group(1))
                flag = (m.group(2) or "").title()
                if not flag and j + 1 < len(lines) and lines[j + 1].title() in ("High", "Low"):
                    flag = lines[j + 1].title()
                break
        if value is None:
            continue  # qualitative result with no number

        flag = flag or _computed_flag(value, low, high)
        analytes.append({
            "key": NAME_MAP.get(name),
            "name": name,
            "value": value,
            "unit": unit,
            "low": low,
            "high": high,
            "flag": flag,
            "collected": collected,
        })

    if not analytes:
        raise NoResultsError("No lab results recognized in this PDF.")
    return {"collected": collected, "dob": dob, "analytes": analytes}
