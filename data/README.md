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
  - `loinc` / `loinc_verified`: NidaanKosha's codes were extracted by an LLM, so they are **unverified** here.
    They are checked by hand against LOINC in step 3, and nothing normalises on them before that (design §3).
- **`eka_manifest.json`** — hashes and PII-check notes for EkaCare validation-set images (step 1, Task 6).

Licence: CC BY-SA 4.0, see `LICENSE`.
