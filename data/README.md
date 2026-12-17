# data/

- **`analytes.csv`** — the 18 analytes synthetic reports are generated from. Built from
  `python -m careledger.data.nidaankosha`, which downloads NidaanKosha-100k (6.8 M rows from Indian lab reports)
  into `data/raw/` (git-ignored) and writes per-LOINC statistics to `data/raw/nidaankosha/analyte_stats.csv`.
  - `unit`: the most common unit for that analyte in NidaanKosha (platelets in lakhs/cumm, as Indian labs print them).
  - `sample_low`/`sample_high`: roughly NidaanKosha's 5th–95th percentile, widened slightly so some generated
    values fall outside the reference range.
  - `ref_low`/`ref_high`: typical adult ranges as printed by Indian labs (blank = one-sided). They are
    representative for synthetic reports, not clinical guidance; sex-specific ranges are simplified to one.
  - `aliases`: the most common printed names in NidaanKosha.
  - `loinc` / `loinc_verified` / `loinc_name`: NidaanKosha's codes were extracted by an LLM, so each was checked
    (step 3, 2026-12-17) against the LOINC table as published by the US National Library of Medicine's Clinical
    Tables API (`clinicaltables.nlm.nih.gov/api/loinc_items/v3`; loinc.org refuses automated fetches). All 18 long
    common names match the analyte; `loinc_name` records them. The API does not return a code's status, so
    "active" is not confirmed. Only `loinc_verified = true` codes are used for normalisation.
  - `plausible_low` / `plausible_high`: wide physiological limits (not reference ranges); a value outside them is
    treated as a misread, never coerced.
- **`eka_manifest.json`** — hashes and PII-check notes for EkaCare validation-set images (step 1, Task 6).

Licence: CC BY-SA 4.0, see `LICENSE`.
