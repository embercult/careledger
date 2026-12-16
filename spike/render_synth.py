"""Spike: generate two synthetic lab reports (HTML -> PDF) and their ground truth.

One source of truth: the row lists below produce both the HTML files in spike/synth/
and spike/synth/ground_truth.json, so the two can never drift apart.
Fictional lab, fictional patient, watermarked SYNTHETIC on every page.
"""
from __future__ import annotations

import json
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

SYNTH = Path("spike/synth")
OUT = Path("spike/out")

LAB = "CareLedger Test Laboratory &mdash; SYNTHETIC"
PATIENT = {"name": "Sushila Devi", "age": "63 Y", "sex": "F"}
DATES = {"collected": "04/11/2026", "reported": "05/11/2026"}

# (section, label, printed result, value, unit column, unit, range, flag, method)
# `printed` is exactly what appears in the Result cell; `value`/`unit` are the ground truth.
BASIC = [
    ("HAEMATOLOGY", "Haemoglobin", "13.5g/dL", "13.5", "", "g/dL", "12.0 - 15.0", None, ""),
    ("HAEMATOLOGY", "Total Leucocyte Count", "7,800", "7800", "cells/cumm", "cells/cumm", "4,000 - 11,000", None, ""),
    ("HAEMATOLOGY", "Platelet Count", "1,50,000", "150000", "/cumm", "/cumm", "1,50,000 - 4,10,000", None, ""),
    ("HAEMATOLOGY", "RBC Count", "4.62", "4.62", "mill/cumm", "mill/cumm", "3.8 - 4.8", None, ""),
    ("HAEMATOLOGY", "PCV", "41.2", "41.2", "%", "%", "36 - 46", None, ""),
    ("HAEMATOLOGY", "MCV", "89.2", "89.2", "fL", "fL", "83 - 101", None, ""),
    ("DIABETES", "HbA1c", "7.2%", "7.2", "", "%", "< 5.7", "H", "HPLC"),
    ("DIABETES", "Mean Blood Glucose", "159.9", "159.9", "mg/dL", "mg/dL", "", None, "Calculated"),
    ("DIABETES", "Glucose Fasting", "126", "126", "mg/dL", "mg/dL", "70 - 100", "H", "Hexokinase"),
    ("THYROID", "TSH", "3.45", "3.45", "µIU/mL", "µIU/mL", "0.27 - 4.2", None, "CLIA"),
    ("CARDIAC", "Troponin I", "<0.01", "<0.01", "ng/mL", "ng/mL", "< 0.04", None, "CLIA"),
    ("URINE", "Urine Glucose", "Negative", "Negative", "", "", "Negative", None, "Dipstick"),
]

DENSE = [
    ("LIPID PROFILE", "Total Cholesterol", "212", "212", "mg/dL", "mg/dL", "< 200", "H", "CHOD-PAP"),
    ("LIPID PROFILE", "Triglycerides", "168", "168", "mg/dL", "mg/dL", "< 150", "H", "GPO-PAP"),
    ("LIPID PROFILE", "HDL Cholesterol", "44", "44", "mg/dL", "mg/dL", "> 40", None, "Direct"),
    ("LIPID PROFILE", "LDL Cholesterol", "134.4", "134.4", "mg/dL", "mg/dL", "< 100", "H", "Calculated"),
    ("LIPID PROFILE", "VLDL Cholesterol", "33.6", "33.6", "mg/dL", "mg/dL", "< 30", "H", "Calculated"),
    ("LIPID PROFILE", "Non HDL Cholesterol", "168", "168", "mg/dL", "mg/dL", "< 130", "H", "Calculated"),
    ("LIPID PROFILE", "Cholesterol / HDL Ratio", "4.82", "4.82", "Ratio", "Ratio", "3.0 - 5.0", None, "Calculated"),
    ("KIDNEY FUNCTION TEST", "Blood Urea", "32", "32", "mg/dL", "mg/dL", "17 - 43", None, "Urease"),
    ("KIDNEY FUNCTION TEST", "Blood Urea Nitrogen", "14.95", "14.95", "mg/dL", "mg/dL", "7 - 20", None, "Calculated"),
    ("KIDNEY FUNCTION TEST", "Serum Creatinine", "1.12", "1.12", "mg/dL", "mg/dL", "0.55 - 1.02", "H", "Jaffe"),
    ("KIDNEY FUNCTION TEST", "eGFR", "54", "54", "mL/min/1.73m²", "mL/min/1.73m²", "> 60", "L", "CKD-EPI"),
    ("KIDNEY FUNCTION TEST", "Uric Acid", "6.1", "6.1", "mg/dL", "mg/dL", "2.6 - 6.0", "H", "Uricase"),
    ("KIDNEY FUNCTION TEST", "Calcium", "9.4", "9.4", "mg/dL", "mg/dL", "8.8 - 10.6", None, "Arsenazo"),
    ("KIDNEY FUNCTION TEST", "Phosphorus", "3.6", "3.6", "mg/dL", "mg/dL", "2.5 - 4.5", None, "Molybdate"),
    ("ELECTROLYTES", "Sodium", "138", "138", "mmol/L", "mmol/L", "136 - 146", None, "ISE"),
    ("ELECTROLYTES", "Potassium", "4.4", "4.4", "mmol/L", "mmol/L", "3.5 - 5.1", None, "ISE"),
    ("ELECTROLYTES", "Chloride", "101", "101", "mmol/L", "mmol/L", "101 - 109", None, "ISE"),
    ("LIVER FUNCTION TEST", "Bilirubin Total", "0.82", "0.82", "mg/dL", "mg/dL", "0.3 - 1.2", None, "Diazo"),
    ("LIVER FUNCTION TEST", "Bilirubin Direct", "0.21", "0.21", "mg/dL", "mg/dL", "< 0.2", "H", "Diazo"),
    ("LIVER FUNCTION TEST", "Bilirubin Indirect", "0.61", "0.61", "mg/dL", "mg/dL", "0.1 - 1.0", None, "Calculated"),
    ("LIVER FUNCTION TEST", "SGOT / AST", "28", "28", "U/L", "U/L", "< 35", None, "IFCC"),
    ("LIVER FUNCTION TEST", "SGPT / ALT", "31", "31", "U/L", "U/L", "< 35", None, "IFCC"),
    ("LIVER FUNCTION TEST", "Alkaline Phosphatase", "96", "96", "U/L", "U/L", "30 - 120", None, "PNPP"),
    ("LIVER FUNCTION TEST", "GGT", "22", "22", "U/L", "U/L", "< 38", None, "IFCC"),
    ("LIVER FUNCTION TEST", "Total Protein", "7.1", "7.1", "g/dL", "g/dL", "6.6 - 8.3", None, "Biuret"),
    ("LIVER FUNCTION TEST", "Albumin", "4.2", "4.2", "g/dL", "g/dL", "3.5 - 5.2", None, "BCG"),
    ("LIVER FUNCTION TEST", "Globulin", "2.9", "2.9", "g/dL", "g/dL", "2.0 - 3.5", None, "Calculated"),
    ("LIVER FUNCTION TEST", "A : G Ratio", "1.45", "1.45", "Ratio", "Ratio", "0.9 - 2.0", None, "Calculated"),
    ("THYROID PROFILE", "T3, Total", "1.08", "1.08", "ng/mL", "ng/mL", "0.8 - 2.0", None, "CLIA"),
    ("THYROID PROFILE", "T4, Total", "8.4", "8.4", "µg/dL", "µg/dL", "5.1 - 14.1", None, "CLIA"),
    ("THYROID PROFILE", "TSH, Ultrasensitive", "5.62", "5.62", "µIU/mL", "µIU/mL", "0.27 - 4.2", "H", "CLIA"),
    ("IRON STUDIES", "Serum Iron", "62", "62", "µg/dL", "µg/dL", "50 - 170", None, "Ferrozine"),
    ("IRON STUDIES", "TIBC", "348", "348", "µg/dL", "µg/dL", "250 - 450", None, "Calculated"),
    ("IRON STUDIES", "Transferrin Saturation", "17.8", "17.8", "%", "%", "20 - 50", "L", "Calculated"),
    ("IRON STUDIES", "Ferritin", "38.2", "38.2", "ng/mL", "ng/mL", "13 - 150", None, "CLIA"),
    ("VITAMINS", "Vitamin B12", "182", "182", "pg/mL", "pg/mL", "211 - 911", "L", "CLIA"),
    ("VITAMINS", "25-OH Vitamin D (Total)", "14.6", "14.6", "ng/mL", "ng/mL", "30 - 100", "L", "CLIA"),
    ("DIFFERENTIAL COUNT", "Neutrophils", "62", "62", "%", "%", "40 - 80", None, "Flow cytometry"),
    ("DIFFERENTIAL COUNT", "Lymphocytes", "29", "29", "%", "%", "20 - 40", None, "Flow cytometry"),
    ("DIFFERENTIAL COUNT", "Monocytes", "6", "6", "%", "%", "2 - 10", None, "Flow cytometry"),
    ("DIFFERENTIAL COUNT", "Eosinophils", "2.5", "2.5", "%", "%", "1 - 6", None, "Flow cytometry"),
    ("DIFFERENTIAL COUNT", "Basophils", "0.5", "0.5", "%", "%", "0 - 2", None, "Flow cytometry"),
    ("DIFFERENTIAL COUNT", "Absolute Neutrophil Count", "4,836", "4836", "cells/cumm", "cells/cumm", "2,000 - 7,000", None, "Calculated"),
    ("DIFFERENTIAL COUNT", "Absolute Lymphocyte Count", "2,262", "2262", "cells/cumm", "cells/cumm", "1,000 - 3,000", None, "Calculated"),
    ("DIFFERENTIAL COUNT", "Erythrocyte Sedimentation Rate", "24", "24", "mm/hr", "mm/hr", "0 - 20", "H", "Westergren"),
]

CSS = """
@page { size: A4; margin: 12mm; }
body { font-family: Arial, Helvetica, sans-serif; font-size: 9.5pt; color: #111; }
.wm { position: fixed; top: 40%; left: 5%; font-size: 90pt; color: rgba(200,0,0,0.10);
      transform: rotate(-30deg); z-index: -1; font-weight: bold; }
h1 { font-size: 14pt; margin: 0; } .sub { font-size: 8pt; color: #555; }
table.hdr td { padding: 1px 10px 1px 0; }
table.res { width: 100%; border-collapse: collapse; margin-top: 6px; }
table.res th { text-align: left; border-bottom: 1.5px solid #000; padding: 3px 4px; }
table.res td { padding: 2px 4px; border-bottom: 0.5px solid #ddd; }
td.sec { font-weight: bold; padding-top: 6px; border-bottom: none; }
b.flag { margin-left: 4px; }
"""
# Dense panel reports in India often pack 40+ rows on one page with small type.
DENSE_CSS = "body { font-size: 7.6pt; } table.res td { padding: 0.5px 4px; } td.sec { padding-top: 2px; }"


def render_html(title: str, rows: list[tuple], dense: bool = False) -> str:
    body = []
    section = None
    for sec, label, printed, _v, unit_col, _u, rng, flag, method in rows:
        if sec != section:
            body.append(f'<tr><td class="sec" colspan="5">{escape(sec)}</td></tr>')
            section = sec
        result = escape(printed) + (f' <b class="flag">{flag}</b>' if flag else "")
        body.append(
            f"<tr><td>{escape(label)}</td><td>{result}</td><td>{escape(unit_col)}</td>"
            f"<td>{escape(rng)}</td><td>{escape(method)}</td></tr>"
        )
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{title}</title>
<style>{CSS}{DENSE_CSS if dense else ""}</style></head><body>
<div class="wm">SYNTHETIC</div>
<h1>{LAB}</h1><div class="sub">Fictional laboratory for software testing. Not a medical document.</div>
<table class="hdr"><tr><td>Patient Name: {PATIENT['name']}</td><td>Age/Sex: {PATIENT['age']} / {PATIENT['sex']}</td></tr>
<tr><td>Collected: {DATES['collected']}</td><td>Reported: {DATES['reported']}</td></tr></table>
<table class="res"><tr><th>Test</th><th>Result</th><th>Unit</th><th>Biological Ref. Interval</th><th>Method</th></tr>
{''.join(body)}</table></body></html>"""


def truth(rows: list[tuple]) -> list[dict]:
    return [
        {"label": label, "printed": printed, "value": v, "unit": u, "range": rng, "flag": flag}
        for _s, label, printed, v, _uc, u, rng, flag, _m in rows
    ]


def main() -> None:
    SYNTH.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    docs = {"synth_basic": BASIC, "synth_dense": DENSE}
    gt = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for name, rows in docs.items():
            html_path = SYNTH / f"report_{name.split('_')[1]}.html"
            html_path.write_text(render_html(name, rows, dense=(name == "synth_dense")), encoding="utf-8")
            page.goto(html_path.resolve().as_uri())
            page.pdf(path=str(OUT / f"{name}.pdf"), format="A4", print_background=True)
            gt[f"{name}.pdf"] = truth(rows)
        browser.close()
    (SYNTH / "ground_truth.json").write_text(json.dumps(gt, ensure_ascii=False, indent=2), encoding="utf-8")
    print({k: len(v) for k, v in gt.items()})


if __name__ == "__main__":
    main()
