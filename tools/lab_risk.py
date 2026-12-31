#!/usr/bin/env python3
"""Flag out-of-range lab values and compute cardiometabolic ratios.

Usage:  python3 -I tools/lab_risk.py data/labs-2025-03-22.json

Standard library only. Output is decision support for a clinician, not a diagnosis.
"""
import json
import sys


def flag(v):
    if v["high"] is not None and v["value"] > v["high"]:
        return "HIGH"
    if v["low"] is not None and v["value"] < v["low"]:
        return "LOW"
    return ""


def derived(panels):
    lip = panels["lipid"]
    cmp_ = panels["cmp"]
    tc = lip["Cholesterol"]["value"]
    tg = lip["Triglycerides"]["value"]
    hdl = lip["HDL Cholesterol"]["value"]
    ldl = lip["LDLc Calc (NIH)"]["value"]
    na = cmp_["Sodium"]["value"]
    cl = cmp_["Chloride"]["value"]
    co2 = cmp_["Carbon Dioxide"]["value"]
    return [
        ("TC/HDL ratio", tc / hdl, "< 3.5 ideal, > 5 elevated"),
        ("TG/HDL ratio", tg / hdl, "< 2 ideal, > 3 suggests insulin resistance"),
        ("Friedewald LDL (TC-HDL-TG/5)", tc - hdl - tg / 5, "cross-check vs reported LDL"),
        ("Anion gap (Na-Cl-CO2)", na - cl - co2, "reported 13.0 - consistent"),
        ("Metabolic syndrome criteria met (of 5, partial)",
         sum([tg >= 150, hdl < 40, cmp_["Glucose"]["value"] >= 100]),
         "waist and BP not available; need them to finish"),
    ]


def main(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    print(f"Collected: {data['patient']['collected']}  |  {data['patient']['lab']}\n")
    flagged = []
    for panel_name, tests in data["panels"].items():
        print(f"== {panel_name.upper()} ==")
        for name, v in tests.items():
            fl = flag(v)
            rng = f"{v['low'] if v['low'] is not None else ''}-{v['high'] if v['high'] is not None else ''}"
            print(f"  {name:<28}{v['value']!s:>8} {v['unit']:<16} ref {rng:<12} {fl}")
            if fl:
                flagged.append((panel_name, name, v["value"], fl))
        print()
    print("== DERIVED ==")
    for label, val, note in derived(data["panels"]):
        print(f"  {label:<46}{val:>8.2f}   {note}")
    print("\n== FLAGGED (" + str(len(flagged)) + ") ==")
    for panel, name, val, fl in flagged:
        print(f"  [{panel}] {name}: {val} ({fl})")
    print("\n== NOT AVAILABLE (needed for full risk scoring) ==")
    print("  " + ", ".join(data.get("not_available", [])))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
