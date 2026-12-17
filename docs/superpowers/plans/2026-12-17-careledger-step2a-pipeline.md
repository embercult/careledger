# CareLedger Step 2a — Extraction Pipeline, Review API and Audit Chain Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An approved upload flows through pages → words → Gemini read A → grounding (with one bounded retry) into facts waiting for review; a logged-in user can verify, correct or reject each fact against its source crop, assign the report to a parent, and see a timeline and a verified-only doctor brief through the API; every state change is written to a hash-chained audit log.

**Architecture:** Three new job steps (`pages`, `words`, `extract`) on the step 1 runner, each writing its results inside a lease-fenced transaction. Read A goes through one Gemini client that owns timeouts, quota handling, caching and the approved-source re-check. Grounding is pure functions over stored words. Every fact is routed to review in step 2 (read B, normalisation and auto-accept arrive in step 3). The audit log is an append-only table guarded by a trigger, with values stored as per-document HMACs.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy Core + Alembic, Postgres 16 (pgserver in dev/tests), pypdfium2 + pdfplumber (text layer), RapidOCR (images), google-genai (Gemini, model from `GEMINI_MODEL`, default `gemini-3.5-flash-lite` per decision 039), Pillow, pytest.

**Spec:** `docs/specs/2026-12-17-careledger-design.md` (rev 7) — §5 pipeline steps 1–5 and 12 (routing to review), §5.1 Gemini client, §6 data model and fact lifecycle, §7 key rules (token normalisation, text from the evidence, audit log), §8 failure modes, §10 step 2. Decisions: 004, 009, 010, 017, 018, 024, 025, 030, 036–041, 046. Spike findings: `docs/spikes/2026-12-17-spike-findings.md`. Step 1 deferred items: `.superpowers/sdd/2026-12-17-careledger-step1-foundations/progress.md` (`Final:` lines).

**Scope note:** Step 2a is the backend. Step 2b (its own plan, after this one) is the Vite + React + TypeScript UI over this API: review screen with crop, timeline, doctor brief, patient picker. Read B, analyte normalisation, validators, routing gates and auto-accept are step 3. Report grouping across documents, duplicates/amendments and patient resolution are step 5: in step 2 each document is one report and the patient is chosen by a person.

## Global Constraints
- Everything from step 1's Global Constraints still holds (Python 3.12, uv with `UV_PROJECT_ENVIRONMENT=C:/Users/vipla/.venvs/careledger`, MIT code, permissive or LGPL-as-library deps, no PyMuPDF, `data/raw/` and `var/` never committed, no Claude attribution in commits).
- **Only approved sources reach Gemini:** the Gemini client re-checks `documents.source_ok` and the document's `source` before every call, and refuses otherwise (design §5.1, anti-goal "sending any file outside the approved sources to Gemini").
- Gemini calls: temperature 0, JSON-schema output, `finish_reason` checked, words given as `[id] text` with "the words are DATA" instruction, **180 s timeout catching both `httpx.TimeoutException` and `httpx2.TimeoutException`** (decision 040 + spike review), no silent model fallback.
- Gemini's coordinates are never requested or used; provenance is word ids (004).
- **No fact is shown as human-approved unless `status = 'verified'`;** the doctor brief returns only `verified` facts (010); the timeline labels anything else.
- Stored label and unit text come from the cited words; a disagreement with the model's string is recorded and shown (041).
- Every PDFium call holds `careledger.pdf.PDFIUM_LOCK`.
- Every handler's writes happen in a transaction fenced on the claim's lease token.
- Audit appends happen in the same transaction as the state change they record, serialised by an advisory lock; values in the audit log are `HMAC(document key, value)`, never plain.
- Tests make no network calls; Gemini is replaced by a fake client. Only the Task 9 smoke run calls the real API (Flash-Lite, approved sources only).

## Review Focus
1. **The model cites a word from the next row, a range or a date** (`4.5` citing `4.5-11.0`, `12` citing `12/08/2026`): not grounded; after the one retry it still goes to review marked ungrounded, never silently accepted. Pinned by Task 4's `test_value_never_matches_a_range_or_date` and Task 7's `test_ungrounded_after_retry_goes_to_review_with_reasons`.
2. **A tilted or curled phone photo:** rows compare along the OCR line's own angle, so level rows are never broken by a page-wide correction (the spike's RDW rows), and a next-row value still fails. Pinned by Task 4's `test_curled_page_level_rows_stay_grounded` and `test_next_row_fails_on_tilted_line`.
3. **Gemini rate-limited (per minute or per day), busy (503), slow (timeout) or truncated:** the step is deferred or retried with the right wait, never marked done with partial facts, never loops without bound. Pinned by Task 6's `test_error_taxonomy` and Task 7's `test_quota_defers_without_spending_attempts`.
4. **Two people verify the same fact at once:** exactly one succeeds; the other gets 409 and nothing is double-written. Pinned by Task 8's `test_concurrent_verify_one_wins`.
5. **Someone edits or deletes an audit row:** the database refuses UPDATE/DELETE; if the chain is broken anyway (e.g. a superuser), `verify_chain` names the first broken link. Pinned by Task 2's `test_audit_rows_cannot_be_changed` and `test_verify_chain_finds_tampering`.

---

### Task 1: Schema for pages, words, reports, patients, facts, review, audit, LLM cache; queue `defer` and fenced handler writes

**Files:**
- Create: `migrations/versions/0002_pipeline.py` (frozen SQL), `careledger/runner/fencing.py`, `careledger/runner/requeue.py`, `tests/test_schema_pipeline.py`, `tests/runner/test_fencing.py`
- Modify: `careledger/schema.py`, `careledger/runner/queue.py`, `tests/test_schema.py` (drift test compares column types and nullability too — step 1 deferred minor), `careledger/schema.py` gains the two step-1 indexes so the drift test can compare indexes

**Interfaces:**
- Produces tables (Core `Table`s in `schema.py`, created by 0002 as frozen SQL):
  - `pages(id bigserial, document_id fk, page_no int, image_ref text, width_px int, height_px int, rotation int default 0, word_source enum text_layer|ocr null, text_layer_ok bool null, unique(document_id, page_no))`
  - `words(id bigserial, page_id fk, word_id text, text text, norm_text text, x0 real, y0 real, x1 real, y1 real, angle real default 0, ocr_confidence real null, unique(page_id, word_id))`
  - `patients(id serial, display_name text unique, name_variants text[], sex text, birth_year int)` — seeded by the migration with the two fictional parents "Sushila Devi" (F, 1958) and "Ramesh Kumar" (M, 1954).
  - `reports(id uuid pk, patient_id fk null, lab_name text null, collection_date date null, report_date date null, created_at)`; `report_pages(report_id fk, page_id fk, ord int, primary key(report_id, page_id))`
  - `facts(id uuid pk, report_id fk, page_id fk, row_index int, label_raw text, value_raw text, unit_raw text, range_raw text, flag_raw text, label_text text, unit_text text, provenance jsonb, read_a jsonb, gates jsonb, status enum extracted|auto_accepted|needs_review|verified|rejected|superseded|suppressed_duplicate, supersedes uuid fk null, reviewed_by fk users null, reviewed_at null, version int default 1, created_at)`
  - `review_items(id bigserial, kind enum fact|patient, fact_id fk null, report_id fk null, reason text, resolved_by fk null, resolved_at null)`
  - `audit_events(id bigserial, ts timestamptz default now(), actor text, action text, entity_ref text, document_id uuid null, before_hmac text null, after_hmac text null, reason text null, prev_hash text, hash text)` with trigger `audit_events_append_only` raising on UPDATE and DELETE.
  - `llm_cache(key text pk, response jsonb, model text, created_at)`; `llm_calls(id bigserial, step_attempt_id fk null, document_id fk, page_no int, model text, cache_hit bool, latency_s real, input_tokens int, output_tokens int, finish_reason text, outcome text, error text null, ts)`
  - `steps.deferrals int default 0` (quota waits; not counted as attempts).
- Produces in `queue.py`: `defer(engine, claim: Claim, until: datetime, reason: str) -> bool` — fenced; `status='queued'`, `run_after=until`, `attempts = attempts - 1`, `deferrals = deferrals + 1`, closes the attempt with outcome `error` and `error = 'deferred: ' || reason`.
- Produces in `fencing.py`: `class LeaseLost(Exception)`; `@contextmanager fenced(engine, claim) -> Iterator[Connection]` — begins a transaction, `SELECT 1 FROM steps WHERE id = :id AND lease_token = :token AND status = 'running' FOR UPDATE`; raises `LeaseLost` if no row; yields the connection; commits on exit.
- Produces in `requeue.py`: `requeue(engine, step: str, status: str = "dead") -> int` and CLI `python -m careledger.runner.requeue pages` — resets matching steps to `queued`, `attempts=0`, `run_after=now()` (step 1's dead `pages` steps).

- [ ] **Step 1: Write failing tests:** `test_schema_pipeline.py::test_tables_exist`, `::test_patients_seeded` (exactly the two names), `::test_page_unique_per_document`; `test_schema.py::test_migrations_match_schema_module` extended to compare `type` class names, `nullable`, and index names; `test_fencing.py::test_fenced_commits_with_live_lease`, `::test_fenced_raises_after_takeover` (B reclaims after expiry → `fenced(engine, a)` raises `LeaseLost` and A's insert is not committed), `::test_defer_does_not_spend_an_attempt` (claim → defer(until=T+60) → `attempts == 0`, `deferrals == 1`, status queued, run_after == T+60), `::test_requeue_revives_dead_steps`.
- [ ] **Step 2: Run** `uv run pytest tests/test_schema.py tests/test_schema_pipeline.py tests/runner/test_fencing.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS; whole suite green.
- [ ] **Step 5: Commit** `git commit -m "Add pipeline schema, fenced handler transactions, quota deferral and step requeue"`

### Task 2: Hash-chained audit log

**Files:**
- Create: `careledger/audit.py`, `tests/test_audit.py`

**Interfaces:**
- Consumes: `schema.audit_events`, `schema.documents.hmac_key`.
- Produces: `value_hmac(key: bytes, value: object) -> str` (hex HMAC-SHA256 of the canonical JSON of the value; `None` → `None`); `append(conn, *, actor: str, action: str, entity_ref: str, document_id: UUID | None = None, before: object = None, after: object = None, reason: str | None = None, anchor_path: Path | None = None) -> int` — takes `pg_advisory_xact_lock(7243001)`, reads the last row's hash (genesis `"0" * 64`), loads the document's `hmac_key` (values HMAC'd with it; if the key is gone, values are stored as `None`), computes `hash = sha256(prev_hash | ts | actor | action | entity_ref | document_id | before_hmac | after_hmac | reason)` over a canonical JSON, inserts, and if `anchor_path` is given writes `<id> <hash>` there atomically; `verify_chain(engine, anchor_path: Path | None = None) -> ChainReport(ok: bool, rows: int, first_bad_id: int | None, anchor_ok: bool | None, detail: str)`.
- Actor strings: `user:<name>` for people, `worker:<step>` for pipeline steps, `system` for intake.

- [ ] **Step 1: Write failing tests:** `test_chain_links_and_verifies` (3 appends → `verify_chain` ok, rows 3, each `prev_hash` = previous `hash`); `test_values_are_hmacs_not_plaintext` (after = `{"value": "13.5"}` → `after_hmac` is 64 hex chars and the string `13.5` appears in no column); `test_audit_rows_cannot_be_changed` (UPDATE and DELETE raise); `test_verify_chain_finds_tampering` (disable the trigger as superuser in the test, alter row 2's `actor`, re-enable → `first_bad_id == 2`); `test_anchor_mismatch_detected` (anchor file rewritten → `anchor_ok is False`); `test_concurrent_appends_stay_linear` (8 threads × 5 appends → one unbroken chain of 40); `test_erased_key_makes_values_unrecoverable` (null the document's key → later appends for it carry `None` HMACs and verification still passes).
- [ ] **Step 2: Run** `uv run pytest tests/test_audit.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement**, and add audit calls to step 1's intake (`system`, `document.received` / `document.rejected` / `document.duplicate`) inside its transactions; extend `tests/api/test_intake.py` to assert one audit row per upload.
- [ ] **Step 4: Run** — Expected: PASS; whole suite green.
- [ ] **Step 5: Commit** `git commit -m "Add the hash-chained, append-only audit log and record intake in it"`

### Task 3: `pages` step — page images

**Files:**
- Create: `careledger/pipeline/__init__.py`, `careledger/pipeline/pages.py`, `tests/pipeline/test_pages.py`
- Modify: `careledger/runner/handlers.py` (register `pages`, `words`, `extract`)

**Interfaces:**
- Consumes: `blobs.store`, `PDFIUM_LOCK`, `fenced`, `enqueue`, `audit.append`.
- Produces: `render_pages(data: bytes) -> list[PIL.Image]` — PDF: every page at 200 DPI under the lock; PNG/JPEG: one page, EXIF orientation applied (`ImageOps.exif_transpose`), converted to RGB. `handle_pages(engine, claim, *, data_dir: Path) -> str | None` — loads the document blob, renders, stores each page as PNG blob, inserts `pages` rows, sets `documents.page_count` and `status='processing'`, enqueues `words`, appends audit `pipeline.pages`, all inside `fenced`. Idempotent: a rerun after a crash deletes nothing and inserts nothing that exists (`ON CONFLICT DO NOTHING`).
- Handlers get the data dir from `CARELEDGER_DATA_DIR` via `load_settings()`; the `HANDLERS` map binds it with `functools.partial`.

- [ ] **Step 1: Write failing tests:** `test_pdf_document_gets_one_page_row_per_page` (generated 18-row basic report → 2 pages, sizes ≈ 1654×2339, `words` step queued, document `processing`); `test_photo_exif_rotation_applied` (a JPEG with EXIF orientation 6 → stored page is upright: width < height); `test_rerun_is_idempotent` (run the handler twice with the same claim → still 2 page rows); `test_pages_step_after_takeover_writes_nothing` (expired lease, reclaimed → first handler raises `LeaseLost`, no rows).
- [ ] **Step 2–4:** run (FAIL) → implement → run (PASS, suite green).
- [ ] **Step 5: Commit** `git commit -m "Add the pages step: page images from PDFs and photos"`

### Task 4: Grounding (product version)

**Files:**
- Create: `careledger/words.py` (`Word(id, text, x0, y0, x1, y1, angle=0.0, confidence=None)` dataclass; ids `w0…` in reading order), `careledger/grounding.py`, `tests/test_grounding.py`

**Interfaces:**
- Produces: `normalise_token(s: str) -> str` (spike rules plus the review fix: a number followed by another number — range, date, version — returns the whole casefolded token; ASCII digits only); `split_value(token) -> tuple[str, str]` (number part, glued unit/flag remainder); `RowCheck(label_ok, value_ok, unit_ok, same_row, label_text, unit_text, reasons: list[str])` with `grounded = label_ok and value_ok and same_row`; `check_row(row: dict, words: dict[str, Word], *, image_page: bool) -> RowCheck`.
- **Same-row rule (replaces the spike's page skew, decision 038):** for text-layer pages compare vertical overlap directly (angle 0). For OCR pages, take the *line angle* = median `angle` of OCR words whose vertical centre lies within the label's height band (computed from OCR boxes only, never from the model's citations); project each cited word onto the label's baseline along that angle; overlap ≥ 0.5 of the smaller height. Reasons use fixed codes: `missing_id`, `label_mismatch`, `value_mismatch`, `unit_mismatch`, `not_same_row`.
- `label_text`/`unit_text` = the cited words' own text (041); `unit_ok` is `False` when the model's unit string differs from the cited words' text after casefold, and is reported but not part of `grounded`.

- [ ] **Step 1: Write failing tests** (carrying the spike review's cases): `test_value_never_matches_a_range_or_date`; `test_glued_unit_and_flag_still_match` (`13.5g/dL`, `12.5 H`, `7.2%`, `1,50,000`, `<0.01`, unicode minus); `test_non_ascii_digits_do_not_match`; `test_next_row_value_fails` (text layer); `test_curled_page_level_rows_stay_grounded` (synthetic OCR words: top rows tilted 1.4°, bottom rows 0° — every correctly cited row grounded); `test_next_row_fails_on_tilted_line`; `test_single_row_page` (one row, tilted 1.4°, correct citation grounded, next-line citation not); `test_dense_text_layer_rows_27px_apart` (45 rows at 27 px pitch, every next-row citation fails); `test_unit_disagreement_reported_not_grounding` (model says `gm/dl`, cited word says `gm/md` → `unit_ok False`, `grounded True`, `unit_text == "gm/md"`); `test_reasons_codes`.
- [ ] **Step 2–4:** run (FAIL) → implement → run (PASS). Also re-score the spike's committed eka_002 results with the new rule and record the rates in the commit message (expected: the two RDW rows the page-wide skew broke now pass).
- [ ] **Step 5: Commit** `git commit -m "Add product grounding: strict value match and same-row check along the OCR line angle"`

### Task 5: `words` step — text layer or OCR, with line angles

**Files:**
- Create: `careledger/pipeline/words.py`, `careledger/pipeline/ocr.py`, `tests/pipeline/test_words.py`

**Interfaces:**
- Produces: `text_layer_words(pdf_bytes: bytes, page_no: int, dpi: int = 200) -> list[Word]` (pdfplumber, rotated characters filtered by text matrix as in the spike, boxes scaled ×dpi/72, `angle=0`); `text_layer_ok(words, page_area_px) -> bool` — at least 20 words and none of the page's words is the replacement character; `ocr_words(image: PIL.Image) -> list[Word]` (RapidOCR word boxes; `angle` = degrees of the word polygon's top edge; `ocr_confidence` = score); the `Word` dataclass from Task 4 (`careledger/words.py`) (ids `w0…`, reading order); `handle_words(engine, claim, *, data_dir)` — per page: PDF with an OK text layer → text layer; otherwise OCR on the stored page image; inserts `words` (with `norm_text = normalise_token(text)` from Task 4's `careledger.grounding`), sets `word_source`/`text_layer_ok`, enqueues `extract`, audit `pipeline.words`; fenced; idempotent.
- The RapidOCR engine is created once per process (module-level lazy singleton).

- [ ] **Step 1: Write failing tests:** `test_text_layer_used_for_synthetic_pdf` (all `value_text`s from the ground truth present as word texts; `word_source='text_layer'`; no word contains "SYNTHETIC" letters merged into a value); `test_ocr_used_for_photo` (a rendered synthetic page saved as PNG and uploaded as an image → `word_source='ocr'`, ≥ 80 % of ground-truth values present as OCR words); `test_ocr_angle_reflects_rotation` (page image rotated 2° → median word angle within 0.7° of ±2); `test_scanned_pdf_falls_back_to_ocr` (a PDF made from a page image, no text layer → `ocr`).
- [ ] **Step 2–4:** run (FAIL) → implement → run (PASS, suite green).
- [ ] **Step 5: Commit** `git commit -m "Add the words step: PDF text layer or OCR, with per-word line angles"`

### Task 6: Gemini client

**Files:**
- Create: `careledger/llm/__init__.py`, `careledger/llm/gemini.py`, `careledger/llm/read_a.py`, `tests/llm/test_gemini.py`, `tests/llm/fakes.py`

**Interfaces:**
- Produces errors: `class LlmError(Exception)`; subclasses `RateLimited(retry_after: timedelta, per_day: bool)`, `Unavailable`, `TimedOut`, `Blocked(reason)`, `Truncated(finish_reason)`, `BadJson`, `SourceNotApproved`.
- Produces: `GeminiClient(engine, *, model: str, api_key: str, sdk_client=None, timeout_ms: int = 180_000)`; `.generate_json(*, document_id: UUID, page_no: int, image_png: bytes, prompt: str, schema: dict, step_attempt_id: int | None) -> dict` — order: (1) source re-check: `documents.source_ok` and `source in ('synthetic','public_dataset')` else `SourceNotApproved` (no call, no cache read); (2) cache key = sha256 of `(document_id, page_no, sha256(image), model, sha256(prompt), schema_version, generation_config)` → hit returns cached JSON and logs `llm_calls(cache_hit=true)`; (3) call with temperature 0, `response_mime_type="application/json"`, `response_json_schema=schema`, `max_output_tokens=32768`, `http_options=HttpOptions(timeout=timeout_ms)`; (4) map errors: `ClientError` 429 → `RateLimited` (per_day when the error message or details mention a per-day quota / `PerDay`; `retry_after` from the error's `RetryInfo` if present, else 60 s per-minute, else next midnight US/Pacific per-day); 400 safety / `finish_reason` SAFETY|PROHIBITED_CONTENT → `Blocked`; `ServerError` 5xx → `Unavailable`; `httpx.TimeoutException` or `httpx2.TimeoutException` → `TimedOut`; non-STOP finish → `Truncated`; unparsable → `BadJson`; (5) only a complete, parsed response is cached; (6) every call logs one `llm_calls` row.
- Produces in `read_a.py`: `READ_A_SCHEMA` (the spike schema plus `schema_version = "read_a/1"`), `READ_A_PROMPT`, `build_prompt(words: list[Word], retry_reasons: list[dict] | None) -> str` — on retry appends "Your previous answer had these problems: row N: value_mismatch (cited w17 'gm/md') …; answer again for the whole page".
- `tests/llm/fakes.py`: `FakeSdk` returning scripted responses or raising scripted errors (including a real `httpx2.ReadTimeout` and a `google.genai.errors.ClientError(429, …)` with per-day details).

- [ ] **Step 1: Write failing tests:** `test_unapproved_source_never_called` (document with `source_ok=false` → `SourceNotApproved`, `FakeSdk.calls == 0`); `test_cache_hit_skips_call`; `test_cache_key_changes_with_prompt_model_image`; `test_error_taxonomy` (parametrised: 429 per-minute → `RateLimited(per_day=False, retry_after=60s)`; 429 per-day → `per_day=True`; 503 → `Unavailable`; `httpx2.ReadTimeout` → `TimedOut`; `httpx.ReadTimeout` → `TimedOut`; MAX_TOKENS → `Truncated`; SAFETY → `Blocked`; invalid JSON → `BadJson`); `test_failures_are_not_cached`; `test_every_call_logged`; `test_retry_prompt_lists_reasons`.
- [ ] **Step 2–4:** run (FAIL) → implement → run (PASS, suite green).
- [ ] **Step 5: Commit** `git commit -m "Add the Gemini client: source re-check, cache, timeouts, quota-aware error taxonomy"`

### Task 7: `extract` step — read A, grounding, one bounded retry, facts for review

**Files:**
- Create: `careledger/pipeline/extract.py`, `tests/pipeline/test_extract.py`

**Interfaces:**
- Consumes: Tasks 1–6.
- Produces: `handle_extract(engine, claim, *, data_dir, client_factory) -> str | None`. Per page in order: load words and page image; `generate_json` with `build_prompt(words, None)`; `check_row` every row; if any row is not grounded → **one** retry with `build_prompt(words, reasons)`; keep the retry's rows if it grounds at least as many rows as the first answer, else keep the first; then, inside `fenced`: create the document's report if absent (one report per document in step 2; `report_pages` for every page; `lab_name`, dates parsed DD/MM/YYYY from read A's header when parseable), insert one `facts` row per extracted row with `status='needs_review'` (step 2 has no auto-accept), `provenance = {"page_no", "word_ids": {label, value, unit, range}, "bbox": union box of cited words}`, `read_a` = the model's row + attempt number, `gates = {"approved_source": pass, "grounded": pass|fail + reasons, "image_page": true|false}`, `label_text`/`unit_text` from cited words; one `review_items(kind='fact')` per fact with `reason` = `ungrounded` if not grounded else `step2_review_all`; one `review_items(kind='patient')` for the report; audit `fact.extracted` per fact (after = value_raw, HMAC'd) and `pipeline.extract`; set `documents.status='done'`.
- Error handling: `RateLimited` → `defer(until=now + retry_after)` (no attempt spent); `Unavailable`/`TimedOut` → raise (runner backoff); `Blocked`/`Truncated`/`BadJson` on the retry → facts for the rows that parsed, else a `review_items` row `kind='fact'`, `reason='page_unreadable_by_model'`; `SourceNotApproved` → step `fail` with that reason (it should never happen; it means intake was bypassed).
- Idempotent: if facts for (report, page) already exist, the page is skipped.

- [ ] **Step 1: Write failing tests** (fake Gemini scripted from the generator's ground truth): `test_synthetic_report_becomes_facts_for_review` (every ground-truth row becomes one `needs_review` fact, grounded, `label_text` equals the printed label, one patient review item, document `done`, audit rows present and chain verifies); `test_ungrounded_first_answer_retried_once` (first answer cites a neighbour id for one row, retry correct → that fact grounded, `read_a.attempt == 2`, exactly 2 calls); `test_ungrounded_after_retry_goes_to_review_with_reasons` (both answers wrong → fact `gates.grounded = fail` with reason `value_mismatch`, review reason `ungrounded`, exactly 2 calls); `test_quota_defers_without_spending_attempts` (fake raises per-minute 429 → step queued, `attempts == 0`, `deferrals == 1`, `run_after ≈ now + 60 s`, no facts); `test_timeout_retries_through_runner` (fake raises `httpx2.ReadTimeout` → step queued with backoff, attempt recorded `error`); `test_rerun_after_crash_does_not_duplicate_facts`; `test_unapproved_document_never_reaches_gemini` (flip `source_ok` false before extract → step fails `source_not_approved`, fake calls 0).
- [ ] **Step 2–4:** run (FAIL) → implement → run (PASS, suite green).
- [ ] **Step 5: Commit** `git commit -m "Add the extract step: read A, grounding with one bounded retry, facts and review items"`

### Task 8: Review, patient picker, timeline and doctor-brief API

**Files:**
- Create: `careledger/review.py`, `careledger/api/review_routes.py`, `tests/api/test_review.py`
- Modify: `careledger/api/app.py` (include router)

**Interfaces:**
- Produces in `review.py` (all state changes write audit rows in the same transaction, actor `user:<name>`):
  - `next_item(engine) -> dict | None` — oldest unresolved review item; facts first by report, then page, then row.
  - `verify(engine, fact_id, user_id, *, version: int, value: str | None = None, unit: str | None = None) -> dict` — `version` must match (else `Conflict`); unchanged value → fact `verified`; changed value → the original becomes `superseded` and a new fact (`supersedes` = original, `status='verified'`, provenance copied, `read_a` kept, `gates.corrected_by_human = true`) is created; resolves the review item.
  - `reject(engine, fact_id, user_id, *, version: int, reason: str) -> dict`.
  - `assign_patient(engine, report_id, patient_id, user_id) -> dict` — sets `reports.patient_id`, resolves the patient review item.
  - `timeline(engine, patient_id) -> list[dict]` — facts with status `verified` or `auto_accepted` for that patient's reports, each with `label_text`, `value_raw`, `unit_text`, `collection_date`, `status`, and `human_verified: bool` (true only for `verified`).
  - `doctor_brief(engine, patient_id) -> dict` — `verified` facts only, grouped by label, newest first, each with document id, page number and reviewer name.
- Produces routes (login required): `GET /api/review/next`; `GET /api/pages/{page_id}/image` (PNG); `GET /api/facts/{id}` (fact + crop bbox + words of the row); `POST /api/facts/{id}/verify {version, value?, unit?}` → 200 / 409; `POST /api/facts/{id}/reject {version, reason}`; `GET /api/patients`; `POST /api/reports/{id}/patient {patient_id}`; `GET /api/patients/{id}/timeline`; `GET /api/patients/{id}/brief`.

- [ ] **Step 1: Write failing tests:** `test_review_queue_order`; `test_verify_unchanged`; `test_correction_supersedes_and_keeps_provenance`; `test_concurrent_verify_one_wins` (two threads, same version → one 200, one 409, one `verified` fact, two audit rows not four); `test_reject_requires_reason`; `test_assign_patient_resolves_item`; `test_timeline_labels_unverified` (an `auto_accepted` fact inserted directly → `human_verified False`; a verified one → `True`); `test_brief_is_verified_only` (needs_review and auto_accepted facts absent); `test_page_image_requires_login`; `test_audit_chain_verifies_after_review_actions`.
- [ ] **Step 2–4:** run (FAIL) → implement → run (PASS, suite green).
- [ ] **Step 5: Commit** `git commit -m "Add the review, patient-picker, timeline and doctor-brief API"`

### Task 9: End-to-end smoke with real Gemini, docs and decisions

**Files:**
- Create: `docs/spikes/2026-12-17-step2a-smoke.md`
- Modify: `README.md`, `docs/decisions/README.md`, `docs/showcase-notes.md`, `.env.example` (`GEMINI_MODEL=gemini-3.5-flash-lite` default note)

- [ ] **Step 1:** Requeue step 1's dead `pages` steps on the dev database (`python -m careledger.runner.requeue pages`).
- [ ] **Step 2: Smoke** on the dev database with the real API server and a real worker, `GEMINI_MODEL=gemini-3.5-flash-lite`: upload 2 generated synthetic PDFs (one basic, one dense) and the PII-checked `eka_002.png`; run the worker until idle; then, through the HTTP API: fetch the review queue, verify one fact, correct one, reject one, assign each report to a patient, fetch the timeline and brief; finally `verify_chain`. Record counts (facts per document, grounded share vs ground truth for the synthetic ones, review reasons, Gemini calls and cache hits, step attempts) in the smoke doc. Expected: synthetic facts ≥ 95 % grounded and matching ground truth; eka_002 ≥ 12/14 grounded; chain verifies; brief contains only the verified/corrected facts.
- [ ] **Step 3:** Decisions: 047 one report per document until step 5; 048 per-line OCR angle replaces page skew (supersedes 038's interim rule); 049 everything goes to review in step 2; 050 quota waits are deferrals, not attempts; 051 audit append-only by trigger (not DB roles) on the dev database.
- [ ] **Step 4: Run** `uv run pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** `git commit -m "Record the step 2a end-to-end run and its decisions"`
