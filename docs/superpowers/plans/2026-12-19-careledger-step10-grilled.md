# Step 10: what the grills settled — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build every decision from the six domain grills of 2026-12-19 (evaluation, report identity and grouping, trust and routing, privacy, pipeline and runtime, the pitch), then record the demo pack and run the evaluation once, with the final rules.

**Architecture:** No new subsystem. Changes land in the existing modules (`route`, `validate`, `review`, `pipeline/group`, `runner`, `demo`, `eval`, `audit`, `whatsapp`), plus two new ones: `careledger/pixel_read.py` (a third read for the gate `pixels_agree`) and `careledger/erase.py` (erasure). Two migrations: 0009 (runtime) and 0010 (privacy). Anything that changes the model-read prompt or the demo files lands before the real runs, so nothing recorded is stale.

**Tech Stack:** Python 3.12 / uv, FastAPI, SQLAlchemy Core, Alembic, Postgres 16 (pgserver), RapidOCR, Gemini free tier, React + Vite + Vitest.

**Spec:** `docs/specs/2026-12-17-careledger-design.md` (rev 7; reworded in Task 17). The settled answers it is overruled by are the grill records, kept with this plan in `docs/grills/2026-12-19-*.md`. The glossary is `CONTEXT.md` (69 terms).

## Global Constraints

- No Claude attribution in commits (no `Co-Authored-By` line).
- Gemini free tier only. Only approved sources ever reach Gemini. No real family data. `var/`, `.env` and `data/raw/` are never committed.
- New code, UI copy and docs use the glossary's words; `tests/test_vocabulary.py` must stay green and gains the old names this plan retires.
- Every task: write the named tests first and watch them fail, implement, then run the task's tests plus the fast suite (`uv run pytest -q -m "not slow"`, and `npx vitest run` when `ui/` changed). Commit per task.
- A value is never auto-checked by a change in this plan that wasn't auto-checked before, except where a task says so. Every new rule moves values towards review, never away from it.
- `eval/RESULTS.md` and its CSVs are only ever written by the evaluation run (Task 19), never by hand.
- Env for every command: `export UV_PROJECT_ENVIRONMENT="C:/Users/vipla/.venvs/careledger"`.

## Review Focus

1. A report whose collection date is printed in two formats on two pages (`12/08/2026`, `12-08-2026`): expected one report, not two (Task 10 test).
2. A verified value the caregiver later reopens while a newer auto-checked value exists: expected the brief drops it and marks the test "newer values not yet checked" (Task 8 + Task 9 tests).
3. Erasing a document whose file is shared by a repeated file: expected the blob kept, everything read from the erased document gone, the audit chain still verifying (Task 11 test).
4. The demo pack recorded, then a demo file's bytes changed: expected `demo` refuses with "pack does not match the demo files", never a live call (Task 1 test).
5. A quota wait that spans midnight Pacific twice: expected two waits kept, the third day gives up, and the document shows "Could not be read" with the reason (Task 2 test).

---

### Task 0: Branch and grill records

- [ ] Branch `step10/grilled` from `main` (merge `step9b/real-runs` into it first: it holds only the glossary and grill notes).
- [x] Grill records are in `docs/grills/2026-12-19-*.md` and the glossary in `CONTEXT.md` (committed with this plan).

### Task 1: Demo pack recording that resumes, talks and pins its model

**Files:** `careledger/demo/pack.py`, `careledger/demo/replay.py`, `careledger/runner/handlers.py`, `tests/demo/test_pack.py`, `tests/demo/test_replay.py`

- [ ] Tests:
  - `test_record_resumes_without_calling_for_recorded_pages`: `.recording` already has 3 keys → the stub live client is called 0 times for them, and the final pack holds all keys.
  - `test_record_prints_each_outcome_and_wait`: the progress callback receives `"extract <file>: busy, retry in 120 s (attempt 3/5)"`-shaped lines.
  - `test_replay_ignores_env_model_and_uses_pack_model`: env `GEMINI_MODEL=x`, pack model `y` → replay serves the `y` answers.
  - `test_demo_refuses_when_pack_does_not_match_files` (Review Focus 4).
- [ ] `record(..., progress: Callable[[str], None] = print)`; `RecordingClient` serves keys already in `.recording`. Promote to `pack.jsonl` only when complete (unchanged).
- [ ] `ReplayClient` reads `model` from the pack's lines; `handlers` stop passing the env model in demo mode.
- [ ] `record` refuses a model other than `gemini-3.5-flash-lite` unless `--model` is given (decision 039).

### Task 2: Runner: give-ups, quota waits and bad keys are visible

**Files:** `migrations/versions/0009_runtime.py`, `careledger/schema.py`, `careledger/runner/{queue,requeue,worker}.py`, `careledger/pipeline/extract.py`, `careledger/llm/gemini.py`, `careledger/intake.py`, `careledger/trace.py`, `careledger/api/{app,models}.py`, `ui/src/routes/inbox.tsx`, `ui/src/copy.ts`, tests beside each.

- [ ] Tests:
  - `test_dead_step_marks_document_could_not_be_read`: after max attempts, and after a lease lost on the last attempt, `documents.status == 'dead'` and an audit `document.gave_up` exists.
  - `test_quota_wait_attempt_outcome_is_deferred`.
  - `test_defer_sets_reason_and_run_after_in_trace`.
  - `test_quota_waits_give_up_after_72h` (Review Focus 5), with a frozen `now`.
  - `test_requeue_resets_deferrals_and_scopes_to_document`.
  - `test_bad_key_gives_up_on_first_attempt`: a 401 → `attempts == 1`, reason "Gemini refused the key or model".
  - `test_repeated_file_audit_says_repeated`.
  - UI `inbox.test.tsx`: shows "Waiting for model quota, resumes …", and a repeated file is not polled and says "Same file as earlier, not read again".
- [ ] Migration 0009: `attempt_outcome` gains `deferred`.
- [ ] `queue.fail`, `dead_letter` and the final-lease branch of `claim` set the document to `dead` in the same fenced transaction.
- [ ] `defer` writes outcome `deferred` and `last_error="quota wait until <iso>"`.
- [ ] `extract` replaces `MAX_DEFERRALS` with `QUOTA_WAIT_LIMIT = timedelta(hours=72)`, measured from the first `deferred` attempt.
- [ ] `gemini.NotConfigured` covers 400/401/403/404 and an empty key; `extract` dead-letters on it, and so does the worker on an unknown step.
- [ ] `requeue --document <id>` resets `deferrals`.
- [ ] Intake writes `document.repeated`.

### Task 3: Dev database recovers instead of timing out

**Files:** `careledger/devdb.py`, `tests/conftest.py`, `tests/test_devdb.py`

- [ ] `test_devdb_waits_when_postmaster_pid_left`: a fake server that becomes ready after 30 s with a leftover `postmaster.pid` → `start` prints "recovering after a crash" and succeeds within 120 s.
- [ ] Never delete `var/pg`. The test cluster (fsync off) may be recreated when recovery fails. Check pgserver's start API for a wait/timeout parameter before writing a polling loop.

### Task 4: Values on a strict bound, and text laid over a page image

**Files:** `careledger/validate.py`, `careledger/pipeline/words.py`, `tests/test_validate.py`, `tests/pipeline/test_words.py`, `tests/fixtures/scanner_app.pdf` (generated in the test)

- [ ] Tests:
  - `test_value_on_strict_bound_is_abnormal`: 200 against `<200` is abnormal and fails `flag_consistent`; 200 against `<=200` is not abnormal.
  - `test_text_over_page_image_is_ocr`: a PDF with a full-page image plus invisible text → `word_source == "ocr"`.
- [ ] `parse_range` returns strictness per bound.
- [ ] `text_layer_ok` is False when one image covers more than 50 % of the page.

### Task 5: The collection date must be grounded

**Files:** `careledger/llm/model_read.py` (`SCHEMA_VERSION = "model_read/2"`), `careledger/pipeline/extract.py`, `careledger/route.py`, `careledger/devseed.py`, `careledger/demo/replay.py`, `careledger/llm/gemini.py`, tests.

- [ ] Tests:
  - `test_ungrounded_collection_date_blocks_auto_check`: a header date whose cited words are absent or parse to another date → gate `dates_valid` fails.
  - `test_grounded_date_in_another_format_passes`: printed `12-Aug-2026`, model gives `2026-08-12`.
- [ ] The model-read schema gains `collection_date_word_ids`, and the prompt asks for them. The default schema version moves to `model_read/2` everywhere it is a parameter default. This empties the cache; that's expected, since nothing is recorded yet.
- [ ] `dates_valid` also requires the cited words to parse to the same date.

### Task 6: A third read, `pixels_agree`

**Files:** create `careledger/pixel_read.py`; modify `careledger/route.py` (GATES), `careledger/eval/faults.py`, `tests/test_pixel_read.py`, `tests/test_route.py`.

- [ ] Tests:
  - `test_corrupted_text_layer_caught_by_pixels`: the step 4 escape (uric acid 5.6 → 5.7 in the text layer, 5.6 in pixels) → `needs_review` with gate `pixels_agree` failed.
  - `test_pixel_read_never_imports_model_read`: an AST check.
  - `test_pixels_agree_runs_only_when_every_other_gate_passes`: the OCR stub is not called otherwise.
- [ ] `read_value_box(png: bytes, bbox) -> str | None` runs RapidOCR on the value's box, padded 4 px. The gate passes only on an exact token match with the value.
- [ ] Amend decision 062: the class "page's own text corrupted, pixels right" is now covered. The faults "both reads see it" stay a measured limit for photos.

### Task 7: How a layout earns and loses trust

**Files:** `careledger/layouts.py`, `careledger/review.py`, `careledger/api/review_routes.py`, `ui/src/components/ValuePanel.tsx`, tests.

- [ ] Tests:
  - `test_small_reports_do_not_earn_trust`: 3 clean reports of 2 values each → not trusted.
  - `test_report_finished_by_dismiss_counts`, and the same for one finished by `assign_patient` and by `answer_grouping`.
  - `test_duplicate_row_rejection_keeps_trust_but_not_clean`.
  - `test_reject_reason_must_be_a_code`: free text → 422.
- [ ] A clean report needs at least 5 verified values (`CLEAN_MIN_VALUES = 5`). `record_review_outcome` is called from `assign_patient`, `dismiss` and `answer_grouping` too.
- [ ] `RejectReason = Literal["not_on_page", "wrong_value", "duplicate_row", "other"]`. A rejection with `duplicate_row` doesn't revoke trust.

### Task 8: What a caregiver can do to a value

**Files:** `careledger/review.py`, `careledger/api/review_routes.py`, `careledger/route.py` (amendment gate text), `ui/src/components/ValuePanel.tsx`, `ui/src/routes/review.tsx`, `ui/src/copy.ts`, tests.

- [ ] Tests:
  - `test_cannot_verify_before_whose_report_is_answered`: 409, status unchanged; the same while "same report?" is open; the same for `reject`.
  - `test_implausible_correction_needs_confirmation`: Hb corrected to 135 → `Implausible` without `confirm=True`.
  - `test_reopen_verified_returns_to_review_and_leaves_brief` (Review Focus 2, with Task 9).
  - `test_verify_keep_previous_does_not_retire`.
  - `test_not_ours_rejects_values_and_closes_questions`: no value of the report appears on any timeline, and an audit event exists.
  - UI: the amendment card says "Verifying replaces 5.4 from the 12/08 report".
- [ ] Add `verify(..., confirm: bool = False, keep_previous: bool = False)`, `reopen(engine, value_id, user_id, *, version)` and `reject_report(engine, report_id, user_id, *, reason="not_ours")`.
- [ ] API: `POST /api/values/{id}/reopen` and `POST /api/reports/{id}/not-ours`. Regenerate `ui/src/api/schema.d.ts`.

### Task 9: The doctor brief tells the truth about what's newer

**Files:** `careledger/review.py` (`doctor_brief`), `ui/src/routes/brief.tsx`, tests.

- [ ] `test_brief_marks_newer_unchecked_values`: a test whose newest value is auto-checked or needs review carries `unchecked_newer: true` and stays at its latest verified value. The brief also shows each value's reference range and lab flag.
- [ ] UI: a line per test, "Newer values not yet checked by a person", linking to the review queue.

### Task 10: Pages and reports group correctly

**Files:** `careledger/pipeline/group.py`, `careledger/review.py` (`assign_patient`), `careledger/patient_match.py`, `tests/pipeline/test_group.py`, `tests/test_review.py`.

- [ ] Tests:
  - `test_date_formats_do_not_split_a_report` (Review Focus 1). A page with lab and date but no name still splits.
  - `test_assigning_a_patient_links_a_resent_report`.
  - `test_shown_again_values_of_an_unassigned_resend_reopen_whose_report`.
  - `test_headerless_photo_asks_same_report`: a "yes" gives the values the earlier report's collection date and patient.
  - `test_value_view_counts_printed_times`: a label printed twice → `printed_times == 2`.
- [ ] `_key` compares `parse_report_date` results, falling back to the raw text.
- [ ] `assign_patient` calls `_link_copies` when the report has no `resent_of` or `amends`.
- [ ] `show_label_again` reopens the patient question when the report has no patient.
- [ ] `_link_copies` asks "same report?" for a headerless file against the newest report from another document within 72 h.
- [ ] "parent" becomes "patient" in code and reasons. "Parent" stays as UI copy only.

### Task 11: Erasure

**Files:** create `careledger/erase.py`; modify `careledger/audit.py`; tests in `tests/test_erase.py`.

- [ ] `test_erase_removes_everything_and_chain_still_verifies` (Review Focus 3): after `erase(engine, document_id, user_id)`:
  - no row references the document: pages, words, values, report links, `reports.header_name`, LLM cache, step trace, WhatsApp inbox and outbox;
  - the blob is gone unless a repeated file shares it;
  - the document key is NULL;
  - `verify_chain` is ok;
  - a `document.erased` event exists with no values in it.
- [ ] `python -m careledger.erase <document_id>`. It asks for confirmation unless `--yes` is given.

### Task 12: Privacy hardening

**Files:** `migrations/versions/0010_privacy.py`, `careledger/schema.py`, `careledger/pipeline/group.py`, `careledger/whatsapp/webhook.py`, `careledger/whatsapp/simulator.py`, `careledger/audit.py`, `careledger/users.py`, `compose.yaml`, `careledger/api/*`, `ui/src/**` (refused), `tests/test_vocabulary.py`, tests.

- [ ] Tests:
  - `test_amends_audit_reason_names_no_tests`.
  - `test_stranger_number_not_stored`: the inbox row holds no run of the sender's digits.
  - `test_verify_without_anchor_warns`: rows but no anchor → `anchor_ok is False`, detail "no anchor: removed tail rows cannot be detected".
  - `test_seed_with_new_password_replaces_old`.
  - `test_compose_passes_only_listed_secrets`: no `env_file`, no `HF_TOKEN`.
  - `test_sim_media_removed_after_intake`.
  - The vocabulary guard gains `rejected` for documents, `auto_accept\w*` and `document.duplicate`.
- [ ] Migration 0010: `document_status` `rejected` → `refused`; `whatsapp_inbox.stranger_hash` (HMAC with `AUDIT_KEY`), with `family_phone` NULL for strangers.
- [ ] Audit reasons carry counts only.
- [ ] `seed_users` upserts the hash when it doesn't verify.

### Task 13: Licence and scrubbed privacy notes

**Files:** `data/LICENSE`, `data/eka_manifest.json`, `data/eval/eka_labels.json`, `tests/test_data_files.py`.

- [ ] `test_privacy_notes_hold_no_identifiers`: no run of 6 or more digits in any `pii_notes`.
- [ ] `data/LICENSE` names `eka_labels.json` and the manifest as derived from the MIT-licensed EkaCare dataset, with its notice. Scrub the order number from `eka_003`'s notes (going forward; history is not rewritten).

### Task 14: The evaluation scores what the glossary says

**Files:** `careledger/eval/{metrics,run,report,faults,__main__,cases}.py`, `tests/eval/*`.

- [ ] Tests:
  - `test_eval_counts_wrong_collection_date_as_critical`.
  - `test_range_error_compares_numbers_and_flags`: `12.0 - 15.5` = `12.0-15.5` = `12.0 to 15.5`; `H`, `↑` and `*` on a high value are all high. A missing flag where the page prints one is a range error; a value out of range with no printed flag is not.
  - `test_headline_is_silent_errors_with_plain_bound`: the text reads "0 silent errors in 124 auto-checked values; across 20 reports, at most 15 % of reports would have one (95 %)".
  - `test_slice_names`: Known layouts, New layouts, Real images, Grouping check.
  - `test_fault_outcomes_use_no_effect`; fault kinds print plain names.
  - `test_repeated_rows_rejected_column`.
  - `test_review_rate_and_auto_check_share_measured_before_caregiver`.
  - `test_flash_sample_off_by_default`.
- [ ] `RESULTS.md` states the simulated-caregiver caveat and describes model read accuracy with plain precision and recall.

### Task 15: Real-image labels gain the printed collection date

**Files:** `data/eval/eka_labels.json`, `careledger/eval/cases.py`, `tests/eval/test_cases.py`.

- [ ] A blind subagent that never sees system output adds `collection_date` (ISO) or `"none printed"` to each usable image's labels, reading the local images in `data/raw/`. This costs no Gemini quota. It is stated as AI-made in the file and in RESULTS.
- [ ] `test_real_image_labels_have_dates_or_none`. Images with `"none printed"` are left out of the date check.

### Task 16: The variance check

**Files:** `careledger/eval/variance.py`, `careledger/eval/__main__.py` (`--variance`), `tests/eval/test_variance.py`.

- [ ] `test_variance_counts_changed_values_between_two_uncached_runs`, with a stub client that changes 1 value.
- [ ] The fixed subset is the first 10 Known-layouts pages by seed. It runs twice with the cache off, and publishes "N of M values changed between two runs".

### Task 17: The docs agree with the code

**Files:** `docs/specs/2026-12-17-careledger-design.md` (rev 8, reworded to the glossary), `docs/decisions/README.md`, `compose.yaml` header, `careledger/pipeline/extract.py` comments.

- [ ] The design doc is reworded like the decision log: substance kept, a rev-8 note at the top. It also fixes:
  - §7: the gates list (14, by their `route.GATES` names); the append-only claim is enforced by a trigger, not a role; erasure is now built.
  - §6: stale column names.
  - §8: "header carry-over" removed.
  - "page split" → "marked unreadable".
  - The confirm step for the brief (Task 9).
- [ ] Decisions to update:
  - 040: the retry text matches the runner's backoff.
  - 046: an open per-step timeout, an accepted risk.
  - 057: "duplicate row" doesn't revoke trust.
  - 062: amended by Task 6.
  - 065: test-printed-twice review happens only on amendments.
  - 010: the brief.
- [ ] New decisions:
  - 071: the evaluation's terms and rules.
  - 072: report identity and grouping.
  - 073: trust and routing (strict bounds, grounded date, `pixels_agree`, clean reports, reopen).
  - 074: privacy (erasure, strangers, refused, secrets, licence).
  - 075: runtime visibility (could not be read, quota wait, 72 h, demo pack pinning).

### Task 18: The pitch

**Files:** create `docs/video-script.md`, `docs/submission-checklist.md`; modify `docs/showcase-notes.md`, `careledger/demo/pack.py` (`_specs`), `demo/files/`, `demo/files.sha256`, `careledger/whatsapp/simulator.py`, tests.

- [ ] Core promise, verbatim everywhere: "Every value in the doctor brief traces back to a highlighted spot on the original report and a caregiver's verification."
- [ ] A photo-like synthetic demo page (rendered PNG with 3° tilt and a mild blur, test code in frame) sent through the WhatsApp simulator. It's added to the demo files and their hashes. `test_demo_photo_is_an_approved_source_and_routes_to_review`.
- [ ] `docs/video-script.md`: 8 minutes, timed beats (hook, why it's hard, follow one value from the photo, auto-check with gates, three failure demos, numbers, trade-offs, reviews, what's broken).
- [ ] `docs/submission-checklist.md`.
- [ ] Time per step from `git log` per step branch, recorded in the showcase notes.

### Task 19: Real runs, then review, merge and push (after the quota reset)

- [ ] Fast and slow suites, UI tests and typecheck, then a Docker smoke test (one upload to values in the review queue).
- [ ] `python -m careledger.demo record --model gemini-3.5-flash-lite`, until complete.
- [ ] `python -m careledger.eval` (all slices), then `--variance`. If the quota runs out, `RESULTS.partial.md` is written and the run resumes after the next reset. RESULTS is never hand-edited.
- [ ] README and showcase notes: the headline numbers and the full "what's broken" list from the new RESULTS.
- [ ] Independent whole-branch review on the most capable available model, one fix pass, then merge to `main` and push.
