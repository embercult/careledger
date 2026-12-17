# Held-out layouts (slice B)

Written on 2026-12-17 by a separate agent, from general knowledge of Indian lab reports, **after** the parser was
tagged `parser-frozen` and without access to any repository file (design §9 temporal holdout). Implemented in
`careledger/generator/heldout.py` as described; the parser was not changed afterwards. Lab names, people and
addresses are fictional; every page also carries the SYNTHETIC watermark and the signed QR.

## Layout H1 — diagnostic-chain style (Flag column, method under test name, unit before value)
- Lab "SUVARNA DIAGNOSTICS — SYNTHETIC", tagline "NABL-style Accredited Laboratory (Synthetic Demo)", fictional address top-right; boxed two-column patient block (Patient Name, Age / Gender, Ref. By | Sample ID, Collected On, Reported On; DD/MM/YYYY with 12-hour time).
- Columns: **Test Description (38 %, left) | Unit (12 %, centre) | Value (14 %, right) | Flag (8 %, centre) | Reference Interval (28 %, left)**; teal header row; method on a second 7 pt grey italic line under each test name ("Method: CLIA").
- Abnormal: bold "H" (red) or "L" (blue) in the Flag column; value not bold.
- Ranges: "13.5 - 17.5"; sex prefix "Female: 12.0 - 15.0"; thresholds in words "Less than 200", "More than 40"; HbA1c on three lines (Non-diabetic / Pre-diabetic / Diabetic).
- Sections (full-width rows): BIOCHEMISTRY, LIPID PROFILE, DIABETES, ENDOCRINOLOGY, VITAMINS, HAEMATOLOGY.
- Numbers: Indian grouping ("7,850", "2,45,000" /cumm); decimals as reported.
- Arial 9 pt; bottom borders only; footer "*** End of Report ***", two signature blocks, "Page 1 of 1 | This is a computer-generated synthetic report."
- Example: `TSH (Ultrasensitive) / Method: CLIA | µIU/mL | 6.84 | H | 0.27 - 4.20`

## Layout H2 — hospital lab style (arrows after value, unit inside range cell)
- Lab "SHREE MEDICARE HOSPITAL LABORATORY (SYNTHETIC)", centred, "Department of Laboratory Medicine", title "LABORATORY INVESTIGATION REPORT"; bordered 3×2 patient table (UHID, Name, Age/Sex | Ward/OPD, Sample Received, Report Date; DD-Mon-YYYY HH:MM).
- Columns: **S.No. (6 %) | Investigation (40 %) | Observed Value (20 %, centre) | Normal Range (Units) (34 %)**; no unit column — unit in parentheses at the end of the range cell ("70 – 100 (mg/dL)"); full grid borders.
- Abnormal: "↑"/"↓" after the value with one space, value and arrow bold.
- Ranges: en dash "13.0 – 17.0 (g/dL)"; "Upto 40 (U/L)"; "Desirable: <200 (mg/dL)"; "Normal: <150 (mg/dL)"; ">40 (mg/dL)"; two-line sex ranges "M: 0.7 – 1.3 / F: 0.6 – 1.1 (mg/dL)"; vitamin D in three bands.
- Sections centred, bold, underlined: HAEMATOLOGY, CLINICAL BIOCHEMISTRY, LIPID PROFILE, THYROID FUNCTION TEST, VITAMIN ASSAYS; S.No. restarts per section.
- Numbers: platelets "2.45 (Lakhs/cumm)"; WBC "7.85" with range "4.00 – 11.00 (x10³/µL)".
- Times New Roman 10 pt; footer note, "--- End of Report ---", signature right, "Checked by: Lab Technician".
- Example: `2 | Serum Creatinine | 1.62 ↑ | M: 0.7 – 1.3 / F: 0.6 – 1.1 (mg/dL)`

## Layout H3 — compact wellness panel (asterisk + status word, "to" ranges, zebra rows)
- Lab "NIRAMAYA PATHCARE SYNTHETIC LABS" in a purple band with "Barcode: NPL-7782-SYN"; one-line patient info separated by " | " (ISO dates); title "WELLNESS PANEL — TEST REPORT"; caption "Profile: Aarogya Comprehensive (Synthetic)".
- Columns: **Parameter (28 %) | Result (12 %, right) | Status (10 %, centre) | Units (12 %) | Bio. Ref. Range (22 %) | Method (16 %, 7.5 pt grey)**.
- Abnormal: asterisk prefix on the result ("*11.2") and "High"/"Low" in Status; normal shows "Normal" (grey).
- Ranges with "to": "12.0 to 15.5"; "<= 200", ">= 40", "< 100".
- No section rows; one flat list in a mixed order.
- Numbers: raw integers without grouping ("245000", "7850" with "/µL").
- Segoe UI 8.5 pt; zebra striping; footer legend "* Value outside reference range.", "~~ End of Report ~~".
- Example: `Haemoglobin | *11.2 | Low | g/dL | 12.0 to 15.5 | Photometry`

(Full text as written by the agent: kept in the session transcript; the above is its complete content, condensed for the repo without changing any specification.)
