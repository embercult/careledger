"""Held-out layouts H1–H3 (slice B), implemented from docs/eval/heldout-layouts.md — descriptions written by a
separate agent after the parser was frozen. printed_rows() is the single source for both the HTML and the
ground truth, so what the page shows and what the eval expects cannot drift apart."""
from __future__ import annotations

from html import escape

from careledger.data import load_lab_tests

METHODS = {"hba1c": "HPLC", "glucose_fasting": "Hexokinase", "glucose_pp": "Hexokinase", "cholesterol_total": "CHOD-PAP",
           "hdl": "Direct", "ldl": "Direct", "triglycerides": "GPO-PAP", "creatinine": "Jaffe", "urea": "Urease",
           "uric_acid": "Uricase", "tsh": "CLIA", "free_t4": "CLIA", "haemoglobin": "Photometry", "wbc": "Flow cytometry",
           "platelets": "Impedance", "vitamin_d": "CLIA", "vitamin_b12": "CLIA", "alt": "Enzymatic"}
SECTIONS_H1 = [("BIOCHEMISTRY", ["glucose_fasting", "glucose_pp", "creatinine", "urea", "uric_acid", "alt"]),
               ("LIPID PROFILE", ["cholesterol_total", "triglycerides", "hdl", "ldl"]), ("DIABETES", ["hba1c"]),
               ("ENDOCRINOLOGY", ["tsh", "free_t4"]), ("VITAMINS", ["vitamin_d", "vitamin_b12"]),
               ("HAEMATOLOGY", ["haemoglobin", "wbc", "platelets"])]
SECTIONS_H2 = [("HAEMATOLOGY", ["haemoglobin", "wbc", "platelets"]),
               ("CLINICAL BIOCHEMISTRY", ["glucose_fasting", "glucose_pp", "hba1c", "creatinine", "urea", "uric_acid", "alt"]),
               ("LIPID PROFILE", ["cholesterol_total", "triglycerides", "hdl", "ldl"]),
               ("THYROID FUNCTION TEST", ["tsh", "free_t4"]), ("VITAMIN ASSAYS", ["vitamin_d", "vitamin_b12"])]
ORDER_H3 = ["hba1c", "glucose_fasting", "glucose_pp", "cholesterol_total", "triglycerides", "hdl", "ldl", "creatinine",
            "urea", "uric_acid", "alt", "tsh", "free_t4", "vitamin_d", "vitamin_b12", "haemoglobin", "wbc", "platelets"]


def _grouped(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(([head] if head else []) + parts + [tail])


def _fmt(v: float, d: int) -> str:
    return f"{v:.{d}f}" if d else str(int(round(v)))


def printed_rows(spec) -> list[dict]:
    """What the held-out layout prints for each row: label, value cell, unit, range cell, flag — plus the
    canonical value (in the lab_test's own unit) for scoring."""
    a = {x.key: x for x in load_lab_tests()}
    female = spec.patient.sex == "F"
    rows = []
    for row in spec.rows:
        an = a[row.lab_test_key]
        d, lo, hi, unit, v = an.decimals, an.ref_low, an.ref_high, an.unit, row.value
        fmt = lambda x: _fmt(x, d)  # noqa: E731
        if spec.layout == "heldout_1":
            if row.lab_test_key in ("platelets", "wbc"):
                k = 100000 if row.lab_test_key == "platelets" else 1
                value, unit_p = _grouped(int(round(v * k))), "/cumm"
                rng = f"{_grouped(int(lo * k))} - {_grouped(int(hi * k))}"
            else:
                value, unit_p = fmt(v), unit
                rng = (f"{fmt(lo)} - {fmt(hi)}" if lo is not None and hi is not None else
                       f"Less than {fmt(hi)}" if hi is not None else f"More than {fmt(lo)}")
            if row.lab_test_key == "hba1c":
                rng = "Non-diabetic: < 5.7\nPre-diabetic: 5.7 - 6.4\nDiabetic: >= 6.5"
            if row.lab_test_key == "haemoglobin":
                rng = f"{'Female' if female else 'Male'}: {rng}"
            flag = row.flag
            value_cell = value
        elif spec.layout == "heldout_2":
            if row.lab_test_key == "wbc":
                value, unit_p = f"{v / 1000:.2f}", "x10³/µL"
                rng = f"{lo / 1000:.2f} – {hi / 1000:.2f} ({unit_p})"
            else:
                value, unit_p = fmt(v), "Lakhs/cumm" if row.lab_test_key == "platelets" else unit
                if row.lab_test_key == "cholesterol_total":
                    rng = f"Desirable: <{fmt(hi)} ({unit_p})"
                elif row.lab_test_key == "triglycerides":
                    rng = f"Normal: <{fmt(hi)} ({unit_p})"
                elif row.lab_test_key == "creatinine":
                    rng = f"M: 0.7 – 1.3\nF: 0.6 – 1.1 ({unit_p})"
                elif row.lab_test_key == "vitamin_d":
                    rng = f"Deficient: <20\nInsufficient: 20 – 30\nSufficient: 30 – 100 ({unit_p})"
                elif lo is not None and hi is not None:
                    rng = f"{fmt(lo)} – {fmt(hi)} ({unit_p})"
                elif hi is not None:
                    rng = f"Upto {fmt(hi)} ({unit_p})" if row.lab_test_key == "alt" else f"<{fmt(hi)} ({unit_p})"
                else:
                    rng = f">{fmt(lo)} ({unit_p})"
            flag = {"H": "↑", "L": "↓"}.get(row.flag, "")
            value_cell = f"{value} {flag}".strip()
        else:  # heldout_3
            if row.lab_test_key in ("platelets", "wbc"):
                k = 100000 if row.lab_test_key == "platelets" else 1
                value, unit_p = str(int(round(v * k))), "/µL"
                rng = f"{int(lo * k)} to {int(hi * k)}"
            else:
                value, unit_p = fmt(v), unit
                if lo is not None and hi is not None:
                    rng = f"{fmt(lo)} to {fmt(hi)}"
                elif hi is not None:
                    rng = f"<= {fmt(hi)}" if row.lab_test_key == "cholesterol_total" else f"< {fmt(hi)}"
                else:
                    rng = f">= {fmt(lo)}"
            flag = {"H": "High", "L": "Low"}.get(row.flag, "")
            value_cell = f"*{value}" if flag else value
        rows.append({"lab_test_key": row.lab_test_key, "label": row.label, "value": v, "value_text": value_cell,
                     "number_text": value, "unit": unit_p, "range_text": rng, "flag": flag})
    return rows


def _order(spec, printed):
    by_key = {p["lab_test_key"]: p for p in printed}
    if spec.layout == "heldout_3":
        return [("", [by_key[k] for k in ORDER_H3 if k in by_key])]
    sections = SECTIONS_H1 if spec.layout == "heldout_1" else SECTIONS_H2
    return [(name, [by_key[k] for k in keys if k in by_key]) for name, keys in sections if any(k in by_key for k in keys)]


def _br(s: str) -> str:
    return "<br>".join(escape(x) for x in s.split("\n"))


CSS = {
    "heldout_1": """body{font-family:Arial,sans-serif;font-size:9pt}.lab{color:#0E5E6F;font-size:18pt;font-weight:bold}
.tag{font-size:8pt;font-style:italic}.addr{position:absolute;right:12mm;top:12mm;font-size:8pt;text-align:right}
.rule{border-bottom:2px solid #0E5E6F;margin:4px 0}.pt{border:1px solid #999;width:100%;font-size:9pt}
table.r{width:100%;border-collapse:collapse;table-layout:fixed;margin-top:6px;position:relative;z-index:1}
table.r th{background:#0E5E6F;color:#fff;font-size:9pt;padding:3px}table.r td{border-bottom:1px solid #ccc;padding:3px}
td.sec{background:#DCEFF2;font-weight:bold;font-size:10pt}.m{font-size:7pt;color:#777;font-style:italic}
.fH{color:#C00000;font-weight:bold}.fL{color:#1F4E9A;font-weight:bold}.c{text-align:center}.rt{text-align:right}""",
    "heldout_2": """body{font-family:'Times New Roman',serif;font-size:10pt}.lab{text-align:center;font-size:16pt;font-weight:bold}
.sub{text-align:center;font-size:9pt}.rule{border-bottom:3px double #000;margin:4px 0}.title{text-align:center;font-weight:bold;text-decoration:underline}
.pt{border-collapse:collapse;width:100%;font-size:8.5pt}.pt td{border:1px solid #000;padding:2px}
table.r{width:100%;border-collapse:collapse;table-layout:fixed;margin-top:6px;position:relative;z-index:1}
table.r th{background:#E0E0E0;border:1px solid #000;padding:3px}table.r td{border:1px solid #000;padding:3px}
td.sec{text-align:center;font-weight:bold;text-decoration:underline}.b{font-weight:bold}.c{text-align:center}""",
    "heldout_3": """body{font-family:'Segoe UI',Helvetica,sans-serif;font-size:8.5pt}.band{background:#5B2C83;color:#fff;height:40px;padding:6px}
.lab{font-size:15pt;font-weight:bold}.bc{float:right;background:#ddd;color:#000;font-family:monospace;font-size:8pt;padding:2px}
.title{color:#5B2C83;font-weight:bold;font-size:10pt}table.r{width:100%;border-collapse:collapse;table-layout:fixed;position:relative;z-index:1}
table.r th{color:#5B2C83;border-bottom:1.5px solid #5B2C83;text-align:left;padding:3px}table.r td{padding:3px}
table.r tr:nth-child(even) td{background:#F4EEF8}.m{font-size:7.5pt;color:#777}.n{font-size:7.5pt;color:#777}.rt{text-align:right}""",
}


def _header(spec) -> str:
    p = spec.patient
    if spec.layout == "heldout_1":
        return f"""<div class="lab">SUVARNA DIAGNOSTICS — SYNTHETIC</div><div class="tag">NABL-style Accredited Laboratory (Synthetic Demo)</div>
<div class="addr">Plot 14, Sector 9, Navi Nagar,<br>Pune 411000<br>Ph: 000-0000000</div><div class="rule"></div>
<table class="pt"><tr><td><b>Patient Name</b> : {escape(p.name)}</td><td><b>Sample ID</b> : {escape(spec.report_id)}</td></tr>
<tr><td><b>Age / Gender</b> : {p.age} Y / {'Female' if p.sex == 'F' else 'Male'}</td><td><b>Collected On</b> : {spec.collection_date} 08:12 AM</td></tr>
<tr><td><b>Ref. By</b> : Dr. Self</td><td><b>Reported On</b> : {spec.report_date} 02:45 PM</td></tr></table>"""
    if spec.layout == "heldout_2":
        return f"""<div class="lab">SHREE MEDICARE HOSPITAL LABORATORY (SYNTHETIC)</div><div class="sub">Department of Laboratory Medicine</div>
<div class="sub">Synthetic Hospital Campus, Ring Road, Nagpur 440000</div><div class="rule"></div><div class="title">LABORATORY INVESTIGATION REPORT</div>
<table class="pt"><tr><td>UHID: {escape(spec.report_id)}</td><td>Name: {escape(p.name)}</td><td>Age/Sex: {p.age} Yrs/{p.sex}</td></tr>
<tr><td>Ward/OPD: OPD-Medicine</td><td>Sample Received: {spec.collection_date} 09:40</td><td>Report Date: {spec.report_date} 13:05</td></tr></table>"""
    return f"""<div class="band"><span class="lab">NIRAMAYA PATHCARE SYNTHETIC LABS</span><span class="bc">Barcode: NPL-7782-SYN</span></div>
<div>Name: {escape(p.name)} | Age: {p.age} Years | Sex: {p.sex} | Lab No: {escape(spec.report_id)} | Collected: {spec.collection_date} 07:55 | Released: {spec.report_date} 18:20 | Client: Walk-in</div>
<div class="title">WELLNESS PANEL — TEST REPORT</div><div>Profile: Aarogya Comprehensive (Synthetic)</div>"""


def table_html(spec) -> str:
    printed = printed_rows(spec)
    out = []
    if spec.layout == "heldout_1":
        out.append('<table class="r"><colgroup><col style="width:38%"><col style="width:12%"><col style="width:14%">'
                   '<col style="width:8%"><col style="width:28%"></colgroup><tr><th>Test Description</th><th>Unit</th>'
                   '<th>Value</th><th>Flag</th><th>Reference Interval</th></tr>')
        for name, rows in _order(spec, printed):
            out.append(f'<tr><td class="sec" colspan="5">{name}</td></tr>')
            for r in rows:
                flag = f'<span class="f{r["flag"]}">{r["flag"]}</span>' if r["flag"] else ""
                out.append(f'<tr><td>{escape(r["label"])}<div class="m">Method: {METHODS[r["lab_test_key"]]}</div></td>'
                           f'<td class="c">{escape(r["unit"])}</td><td class="rt">{escape(r["value_text"])}</td>'
                           f'<td class="c">{flag}</td><td>{_br(r["range_text"])}</td></tr>')
        out.append("</table>")
    elif spec.layout == "heldout_2":
        out.append('<table class="r"><colgroup><col style="width:6%"><col style="width:40%"><col style="width:20%">'
                   '<col style="width:34%"></colgroup><tr><th>S.No.</th><th>Investigation</th><th>Observed Value</th>'
                   '<th>Normal Range (Units)</th></tr>')
        for name, rows in _order(spec, printed):
            out.append(f'<tr><td class="sec" colspan="4">{name}</td></tr>')
            for i, r in enumerate(rows, start=1):
                cls = ' class="c b"' if r["flag"] else ' class="c"'
                out.append(f'<tr><td class="c">{i}</td><td>{escape(r["label"])}</td><td{cls}>{escape(r["value_text"])}</td>'
                           f'<td>{_br(r["range_text"])}</td></tr>')
        out.append("</table>")
    else:
        out.append('<table class="r"><colgroup><col style="width:28%"><col style="width:12%"><col style="width:10%">'
                   '<col style="width:12%"><col style="width:22%"><col style="width:16%"></colgroup><tr><th>Parameter</th>'
                   '<th>Result</th><th>Status</th><th>Units</th><th>Bio. Ref. Range</th><th>Method</th></tr>')
        for _, rows in _order(spec, printed):
            for r in rows:
                status = r["flag"] or '<span class="n">Normal</span>'
                out.append(f'<tr><td>{escape(r["label"])}</td><td class="rt">{escape(r["value_text"])}</td><td>{status}</td>'
                           f'<td>{escape(r["unit"])}</td><td>{escape(r["range_text"])}</td>'
                           f'<td class="m">{METHODS[r["lab_test_key"]]}</td></tr>')
        out.append("</table>")
    return "".join(out)


FOOTERS = {
    "heldout_1": '<div style="text-align:center">*** End of Report ***</div><div>Dr. A. Example, MD (Path) — Consultant Pathologist'
                 ' &nbsp; | &nbsp; Dr. B. Sample, MD (Biochem) — Biochemist</div>',
    "heldout_2": '<div><i>Note: Results relate only to the sample tested. Kindly correlate clinically.</i></div>'
                 '<div style="text-align:center">--- End of Report ---</div><div>Checked by: Lab Technician &nbsp; | &nbsp; '
                 'Dr. A. Example, MD (Path), Head, Laboratory Medicine</div>',
    "heldout_3": '<div>* Value outside reference range.</div><div>Sample type: Serum / EDTA whole blood.</div>'
                 '<div style="text-align:center">~~ End of Report ~~</div><div>Dr. A. Example, MD (Path) — Authorised Signatory</div>',
}
LAB_NAMES = {"heldout_1": "SUVARNA DIAGNOSTICS — SYNTHETIC", "heldout_2": "SHREE MEDICARE HOSPITAL LABORATORY (SYNTHETIC)",
             "heldout_3": "NIRAMAYA PATHCARE SYNTHETIC LABS"}
