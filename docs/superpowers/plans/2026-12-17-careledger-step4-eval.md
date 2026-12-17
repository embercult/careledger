# CareLedger Step 4 — Evaluation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `python -m careledger.eval` produces `eval/RESULTS.md`: per slice, the critical-error rate among facts shown to the user with 95 % bootstrap confidence intervals by document, next to the review rate and the auto-accept share; plus field-level precision/recall/F1, read A/B agreement, fault-injection catch rate with every fault that got through, latency and quota per page, and a 20-page 3.8 Flash comparison.

**Architecture:** A `careledger/eval/` package runs the real pipeline (pages → words → Gemini read A → grounding → route) on three slices in a fresh database, then a **simulated review** in report order: a "reviewer" verifies each fact shown for review, correcting it from the ground truth when it is wrong, and assigns the right parent — so layouts earn and lose trust exactly as they would in use, and later reports can be auto-accepted. Metrics compare every fact a user would be shown (auto-accepted and verified) with the ground truth. Fault injection reuses the pipeline with a ground-truth read A (no quota) and injected faults.

**Tech Stack:** Python 3.12, the existing pipeline, real Gemini (`gemini-3.5-flash-lite`, and `gemini-3.8-flash` for the comparison sample), numpy for bootstrap, embedded Postgres.

**Spec:** `docs/specs/2026-12-17-careledger-design.md` (rev 7) §9 (headline, slices, fault injection, also-list, limitations), decisions 023, 026, 039, 041, 049, 052, 054–057.

**User decision (2026-12-17):** the author asked Claude to label slice C. Labels are made by a separate agent that never sees the pipeline's output (blind), which also records the residual-PII check per image; RESULTS.md and the video state "labels by an AI (Claude), not a person".

## Global Constraints
- Only approved sources reach Gemini; every slice C image is PII-checked (by the labelling agent) and recorded in `data/eka_manifest.json` before any call.
- Free-tier budget: one full eval ≤ ~250 Flash-Lite calls and ≤ 20 3.8-Flash calls; the Gemini cache makes reruns free; quota waits are deferrals (050).
- **Temporal holdout:** the commit that freezes read B, normalisation, validators and routing is tagged `parser-frozen` before the held-out layouts exist; the held-out layout descriptions are written by a separate agent that has not seen `readb.py`.
- Zero errors in N facts is reported as "≤ 3/N (95 %)", never "0 %".
- Critical error = a shown fact whose analyte, numeric value (after normalisation) or unit differs from the ground truth, or a shown fact that does not exist in the ground truth.
- The eval never writes to the dev database: it creates and drops its own database on the local Postgres.

## Review Focus
1. **The simulated reviewer sees the truth:** it must only fix what a careful person would fix on the shown crop; it may not "know" about facts it was never shown, and auto-accepted facts are never corrected by it. Pinned by Task 3's `test_reviewer_never_touches_auto_accepted`.
2. **A missed row** (in truth, never extracted) is not "shown", so it is not a critical error, but it must count against recall. Pinned by Task 3's `test_missed_rows_count_in_recall_not_errors`.
3. **Bootstrap by document, not by fact:** facts of one report are correlated. Pinned by Task 3's `test_bootstrap_resamples_documents`.
4. **Fault injection that the pipeline catches only by luck** (e.g. a corrupted digit that happens to equal another row's value) must be reported as caught only if it did not reach `auto_accepted`/`verified` with the wrong value. Pinned by Task 4's `test_fault_outcome_classification`.
5. **Quota exhaustion mid-eval:** the run pauses (deferrals) and resumes from the cache; partial results are never written as final. Pinned by Task 3's `test_incomplete_run_is_not_reported`.

---

### Task 1: Freeze, then held-out layouts (slice B)
- Tag `parser-frozen` at the start of this task (after this plan's commit).
- A separate agent (no access to `careledger/readb.py`, `route.py`, `normalise.py`) writes descriptions of 3 Indian lab-report layouts different from `basic`/`dense` (header wording, column order, flag placement, unit placement, section styling, fonts). Saved verbatim to `docs/eval/heldout-layouts.md`.
- Implement them as generator layouts `heldout_1..3` exactly as described (generator changes only; no parser changes after the tag — any parser change found necessary is recorded as a finding, not made).
- Tests: `tests/generator/test_heldout.py` — each held-out layout renders, carries the signed QR on every page, and every ground-truth value is in the text layer.
- Commit `"Add three held-out report layouts written from independent descriptions (slice B)"`.

### Task 2: Slice C — fetch, blind labels, PII check
- Fetch lab-report images until 40 candidates (`careledger.data.ekacare fetch`), skipping prescriptions.
- A labelling agent (fresh context, sees only images and the label schema, never pipeline output) labels each image: per result row `label`, `value`, `unit`, `range`, `flag` as printed; plus `capture` (digital | photo), `usable` (bool, with reason) and `pii_notes`; sets `pii_checked` only when nothing identifying remains. Output `data/eval/eka_labels.json` (values and labels only, no names) and updates the manifest via `mark_checked`.
- Target ≥ 30 usable, PII-checked images. Tests: `tests/eval/test_labels.py` validates the label file's schema and that every labelled image is PII-checked in the manifest.
- Commit `"Label the EkaCare slice blind (AI labeller, stated) and record its PII checks"`.

### Task 3: Eval harness, simulated review, metrics
**Files:** `careledger/eval/{__init__,__main__,slices,run,review_sim,metrics,report}.py`, `tests/eval/*`.
- `slices.build(slice_name, n) -> list[Case]`: A = n generated reports from `basic`/`dense`; B = n from `heldout_*`; C = labelled EkaCare images. `Case(document_bytes, mime, truth_rows, patient, capture)`.
- `run.run_slice(engine, settings, cases, model) -> list[CaseResult]`: fresh DB; ingest each case in order; run the worker until idle (real Gemini through `GeminiClient`; quota waits honoured); after each report, the simulated reviewer acts; record per-fact outcome, per-page latency and calls.
- `review_sim.review(engine, report_id, truth_rows, patient_id)`: assigns the true parent; for each fact in the review queue for this report: matching truth row by analyte/label → verify if value and unit match, else correct to the truth value; a fact with no truth row → reject ("Not a test result"). Never touches `auto_accepted` facts.
- `metrics`: matching of shown facts to truth rows (by analyte key, else normalised label); critical errors; review rate (facts routed to review / facts extracted); auto-accept share; field-level P/R/F1 of read A before review; A/B agreement on text pages; latency/quota; `bootstrap_ci(per_doc_counts, stat, n=2000, seed=0)` resampling documents.
- `report.write(results) -> eval/RESULTS.md`, with the stated limitations and "labels by an AI (Claude)".
- Tests (no network; ground-truth read A): `test_reviewer_never_touches_auto_accepted`, `test_missed_rows_count_in_recall_not_errors`, `test_bootstrap_resamples_documents`, `test_zero_errors_reported_as_upper_bound`, `test_incomplete_run_is_not_reported`, `test_end_to_end_small_eval` (3 synthetic reports → RESULTS.md has the table).
- Commit `"Add the evaluation harness with a simulated reviewer and bootstrapped confidence intervals"`.

### Task 4: Fault injection
**Files:** `careledger/eval/faults.py`, `tests/eval/test_faults.py`.
- Fault kinds on synthetic text-layer reports with a trusted layout (so faults have a chance to be auto-accepted): `word_digit` (one digit of a value word changed in the stored words, read A follows the corrupted word), `word_decimal` (decimal point moved), `read_a_only` (read A value changed, words intact), `both_reads_shift` (read A and read B both take the next row's value — words of two rows swapped).
- `run_faults(engine, settings, n_per_kind) -> list[FaultResult]` with outcome `caught` (routed to review, or rejected/corrected by the simulated reviewer) or `escaped` (auto-accepted with the wrong value); every escaped fault is listed in RESULTS.md with its gates.
- Test: `test_fault_outcome_classification`.
- Commit `"Add fault injection and publish every fault that escaped"`.

### Task 5: Run it, write it up
- Run `python -m careledger.eval --slices A,B,C --flash-sample 20` with real Gemini; then once more uncached for run-to-run variance on 10 pages.
- Commit `eval/RESULTS.md` and the raw per-fact CSV; decisions 058 (AI labeller, stated), 059 (simulated reviewer rules), 060 (critical-error definition); showcase notes with the headline numbers; README "Results" section.
- Commit `"Run the evaluation and publish the results"`.
