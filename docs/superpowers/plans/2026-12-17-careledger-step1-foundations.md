# CareLedger Step 1 — Foundations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The ground the pipeline stands on: a Postgres schema with users and documents, a fenced job runner that survives a killed worker, synthetic reports carrying a signed QR, the EkaCare manifest, the approved-source guard, and an upload API that turns an approved file into a document with a queued first step.

**Architecture:** Python package `careledger/` (FastAPI + SQLAlchemy Core + Alembic on Postgres 16). The job runner is plain SQL over a `steps` table (`FOR UPDATE SKIP LOCKED`, `lease_token` fencing, `run_after` backoff). Intake asks `SourceGuard` (signed QR or dataset manifest) before storing anything. Development and tests run Postgres through `pgserver` (embedded Postgres 16 binaries from pip) because Docker Desktop's engine is not available on the dev host; Docker Compose arrives with step 6. Execution is native (superpowers:executing-plans); the author asked for no check-ins unless essential.

**Tech Stack:** Python 3.12, uv, FastAPI, SQLAlchemy 2 Core, Alembic, psycopg 3, pgserver (dev/test), pypdfium2, pdfplumber, Playwright (PDF rendering), qrcode (generation), zxing-cpp (decoding), pyarrow (NidaanKosha), pytest, httpx (TestClient).

**Spec:** `docs/specs/2026-12-17-careledger-design.md` (rev 7) — §3 Constraints, §5 Architecture, §5.1 Components, §6 Data model, §10 step 1. Decisions: 014, 015, 018, 021, 024–026, 029, 033, 034, 036–041. Spike findings: `docs/spikes/2026-12-17-spike-findings.md`.

**Scope note:** Step 1 only. The read A / grounding product code is step 2; the review's carried test cases (SDK `httpx2` timeout class, strict value match, skew on single-row / dense / text-layer pages) belong in the step 2 plan, not here.

## Global Constraints
- Python 3.12, deps via `uv`; every uv command with `UV_PROJECT_ENVIRONMENT=C:/Users/vipla/.venvs/careledger` on this host.
- Code licence MIT; every new dependency must be MIT/BSD/Apache-2.0/PSF/LGPL (LGPL only as an imported library) — recorded in `docs/spikes/licences.md`. No PyMuPDF.
- Data: only synthetic reports and the EkaCare validation set; nothing from outside the approved sources is stored as an approved document or ever reaches Gemini. No Gemini calls in step 1.
- `data/raw/` is git-ignored; real EkaCare images and NidaanKosha parquet files are never committed.
- Synthetic reports: fictional lab "CareLedger Test Laboratory — SYNTHETIC", every page watermarked "SYNTHETIC", every page carries the signed QR.
- The approved-source guard is an **accident guard**, not security (033): the QR secret lives in `.env`.
- Secrets (`QR_SECRET`, `SESSION_SECRET`, `SEED_PASSWORD`) come from env; tests use fixed test values; never commit `.env`.
- Every completing write by a worker is fenced: `UPDATE … WHERE id = :id AND lease_token = :mine`.
- Commits carry no Claude attribution.

## Review Focus
1. **The same file uploaded twice, even at the same moment:** both requests succeed; one is the original, the other a document with `duplicate_of` set to it; neither errors. Pinned by Task 7's `test_concurrent_duplicate_uploads_link`.
2. **A photo of a synthetic page that is small, rotated or blurred so the QR can't be read:** rejected with reason `qr_unreadable`, never approved by fallback. Pinned by Task 6's `test_unreadable_qr_is_rejected_not_approved`.
3. **A tampered or foreign QR** (wrong signature, someone else's secret, plain-text QR): rejected `qr_bad_signature`. Pinned by Task 6's `test_tampered_qr_rejected`.
4. **A worker whose lease expired while it was still working:** its late `complete()` changes nothing and returns `False`; the step's result is the second worker's. Pinned by Task 2's `test_zombie_completion_is_fenced_out`.
5. **An upload that is not a PDF/PNG/JPEG, is empty, or is over 20 MB:** 4xx with a reason; nothing stored, no step queued. Pinned by Task 7's `test_bad_uploads_rejected_before_storage`.

---

### Task 1: Package skeleton, settings, schema, Postgres test harness, seeded users

**Files:**
- Create: `careledger/__init__.py`, `careledger/settings.py`, `careledger/db.py`, `careledger/schema.py`, `careledger/users.py`, `alembic.ini`, `migrations/env.py`, `migrations/versions/0001_foundations.py`, `tests/conftest.py`, `tests/test_schema.py`, `tests/test_users.py`
- Modify: `pyproject.toml` (deps; `testpaths = ["tests"]` already), `.env.example`, `docs/spikes/licences.md` (new deps)

**Interfaces:**
- Produces: `Settings` (pydantic-free dataclass) with `database_url: str`, `data_dir: Path` (default `var/`), `qr_secret: bytes`, `session_secret: str`, `seed_password: str`; `load_settings() -> Settings` (from env / `.env`).
- Produces: `careledger.db.make_engine(url: str) -> Engine`; `careledger.db.migrate(url: str) -> None` (Alembic upgrade head).
- Produces: `careledger.schema` SQLAlchemy Core `Table`s: `users(id, name unique, password_hash)`, `documents(id uuid pk, channel, channel_message_id, sender, sha256 not unique, duplicate_of fk null, source enum synthetic|public_dataset|none, source_ok bool, reject_reason null, hmac_key bytea null, page_count null, blob_ref null, received_at, status enum received|rejected|processing|done|dead, uploaded_by fk users)`, unique `(channel, channel_message_id)` where not null; `steps(id bigserial, document_id fk, step text, status enum queued|running|done|dead, attempts int, max_attempts int default 5, run_after timestamptz, lease_until null, lease_token uuid null, last_error null, output_ref null, unique(document_id, step))`; `step_attempts(id, step_id fk, attempt, started_at, ended_at null, outcome enum ok|error|lease_lost null, error null, worker text)`.
- Produces: `careledger.users.seed_users(engine, password: str) -> None` creates "Viplav" and "Sibling" idempotently; `verify_login(engine, name, password) -> int | None` (user id). Password hash: `hashlib.scrypt` (n=2**14, r=8, p=1, 16-byte salt), stored as `scrypt$<salt hex>$<hash hex>`.
- Produces (tests): fixture `pg_url` (session: one pgserver under `%USERPROFILE%/.careledger-pgtest`, a template DB migrated once) and fixture `db` (function: a fresh database cloned from the template, yields an `Engine`).

- [ ] **Step 1: Add deps** `fastapi`, `uvicorn`, `sqlalchemy>=2`, `alembic`, `psycopg[binary]>=3`, `python-multipart`, `itsdangerous`, `qrcode[pil]`, `zxing-cpp`, `pyarrow`; dev: `pgserver`, `httpx`. Re-run `spike/check_licences.py`-style check for the new packages and append a "Step 1 dependencies" table to `docs/spikes/licences.md` by hand (do not re-run the script over the file).
- [ ] **Step 2: Write failing tests**
  - `test_schema.py::test_migration_creates_tables` — after `migrate`, `inspect(engine).get_table_names()` ⊇ `{"users","documents","steps","step_attempts"}`.
  - `test_schema.py::test_step_unique_per_document` — inserting the same `(document_id, step)` twice raises `IntegrityError`.
  - `test_schema.py::test_sha256_not_unique` — two documents with the same sha256 insert fine.
  - `test_users.py::test_seed_is_idempotent` — `seed_users` twice → exactly 2 users named `{"Viplav","Sibling"}`.
  - `test_users.py::test_login` — right password → user id; wrong password → `None`; unknown name → `None`; stored hash starts `scrypt$` and does not contain the password.
- [ ] **Step 3: Run** `uv run pytest tests/test_schema.py tests/test_users.py -q` — Expected: FAIL (module not found).
- [ ] **Step 4: Implement** the files above; migration 0001 creates the four tables and enums exactly as in Interfaces.
- [ ] **Step 5: Run** the same command — Expected: PASS. Then `uv run pytest -q` (whole suite, incl. `tests/spike`) — Expected: all pass.
- [ ] **Step 6: Commit** `git commit -m "Add package skeleton, Postgres schema for users, documents and steps, and seeded users"`

### Task 2: Job runner queue with fenced leases

**Files:**
- Create: `careledger/runner/__init__.py`, `careledger/runner/queue.py`, `tests/runner/test_queue.py`

**Interfaces:**
- Consumes: `schema.steps`, `schema.step_attempts`, fixture `db`.
- Produces: `Claim` dataclass `(step_id: int, document_id: UUID, step: str, attempt: int, lease_token: UUID)`.
- Produces in `queue.py`:
  - `enqueue(conn, document_id: UUID, step: str, *, run_after: datetime | None = None, max_attempts: int = 5) -> int` — idempotent: `INSERT … ON CONFLICT (document_id, step) DO NOTHING`, returns the step id either way.
  - `claim(engine, worker: str, *, lease_seconds: int = 60, now: datetime | None = None) -> Claim | None` — one transaction: pick the oldest step where `(status='queued' AND run_after <= now) OR (status='running' AND lease_until < now)`, `FOR UPDATE SKIP LOCKED LIMIT 1`; set `status='running'`, new `lease_token`, `lease_until = now + lease`, `attempts = attempts + 1`; insert a `step_attempts` row. A reclaimed expired lease closes the previous attempt row with `outcome='lease_lost'`.
  - `complete(engine, claim: Claim, output_ref: str | None = None) -> bool` — fenced; sets `done`, clears lease, closes attempt `ok`; `False` (and no change) if the token no longer matches.
  - `fail(engine, claim: Claim, error: str, *, now: datetime | None = None) -> bool` — fenced; if `attempts >= max_attempts` → `dead`, else `queued` with `run_after = now + BACKOFF[attempts-1]`; closes attempt `error`.
  - `extend(engine, claim: Claim, lease_seconds: int = 60) -> bool` — fenced heartbeat.
  - `BACKOFF = (timedelta(seconds=10), timedelta(seconds=30), timedelta(minutes=2), timedelta(minutes=10))` (last value repeats).
  - `now` parameters exist so tests control time; default `datetime.now(timezone.utc)`.

- [ ] **Step 1: Write failing tests** in `tests/runner/test_queue.py`:
  - `test_enqueue_is_idempotent` — enqueue twice → same id, one row.
  - `test_claim_takes_oldest_ready_and_skips_future` — a step with `run_after` in the future is not claimed; the ready one is.
  - `test_two_claimers_get_different_steps` — two steps; claim from two threads (barrier-synchronised) → two different `step_id`s, neither `None`.
  - `test_complete_marks_done_and_records_attempt` — `complete` → `True`, status `done`, one attempt row `ok` with `ended_at`.
  - `test_expired_lease_is_reclaimed` — claim with `lease_seconds=60` at t0; claim at t0+61 s by worker B → same step, `attempt == 2`, first attempt row `lease_lost`.
  - `test_zombie_completion_is_fenced_out` — A claims, lease expires, B reclaims; `complete(A)` → `False` and status still `running` with B's token; `complete(B)` → `True`, status `done`.
  - `test_fail_schedules_backoff_then_dead_letters` — `max_attempts=3`: fail #1 → queued, `run_after = now + 10 s`; fail #2 → `+30 s`; fail #3 → `dead`, `last_error` = the error text.
  - `test_extend_is_fenced` — `extend` with a stale token → `False`, `lease_until` unchanged.
- [ ] **Step 2: Run** `uv run pytest tests/runner/test_queue.py -q` — Expected: FAIL (import error).
- [ ] **Step 3: Implement** `queue.py` in raw SQL via `sqlalchemy.text` (design: "the runner's queue queries in raw SQL").
- [ ] **Step 4: Run** — Expected: PASS; whole suite green.
- [ ] **Step 5: Commit** `git commit -m "Add Postgres job queue with SKIP LOCKED claims, fenced leases, backoff and dead-lettering"`

### Task 3: Worker process and crash resume

**Files:**
- Create: `careledger/runner/worker.py`, `careledger/runner/handlers.py`, `tests/runner/test_worker.py`

**Interfaces:**
- Consumes: Task 2's `claim`, `complete`, `fail`, `extend`, `Claim`.
- Produces: `Handler = Callable[[Engine, Claim], str | None]` (returns `output_ref`); `HANDLERS: dict[str, Handler]` in `handlers.py` with step 1's only real step `"noop"` (returns `None`) and `"pages"` registered as a placeholder that raises `NotImplementedError("pages: step 2")` — so a queued `pages` step dead-letters visibly instead of vanishing.
- Produces: `run_once(engine, worker: str, handlers=HANDLERS, *, now: datetime | None = None, lease_seconds: int = 60) -> bool` (claimed and processed one step?) and `run_forever(engine, worker: str, poll_seconds: float = 1.0, stop: threading.Event | None = None)`; CLI `python -m careledger.runner.worker` runs `run_forever` with worker name `f"{hostname}:{pid}"`.
- A handler exception → `fail(claim, repr(exc))`; an unknown step name → `fail` with `unknown step '<name>'`.

- [ ] **Step 1: Write failing tests:**
  - `test_run_once_completes_noop` — enqueue `noop`, `run_once` → `True`, status `done`.
  - `test_handler_exception_is_recorded_and_retried` — handler raising `ValueError("boom")` → status `queued`, `last_error` contains `boom`, attempt row `error`.
  - `test_unknown_step_fails_with_reason`.
  - `test_killed_worker_resumes_elsewhere` — enqueue a step `"sleepy"` whose handler (installed via env var `CARELEDGER_TEST_HANDLERS=1`) sleeps 30 s; start `python -m careledger.runner.worker` as a subprocess with `CARELEDGER_LEASE_SECONDS=2`; wait until the step is `running`; `proc.kill()`; then `run_once` in-process with `now` = real now + 3 s and a fast handler map `{"sleepy": lambda e, c: None}` → step `done`, `attempts == 2`, first attempt `lease_lost`.
- [ ] **Step 2: Run** `uv run pytest tests/runner/test_worker.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement**; the worker reads `DATABASE_URL` and `CARELEDGER_LEASE_SECONDS` (default 60) from env; the test-handler hook is only active when `CARELEDGER_TEST_HANDLERS=1`.
- [ ] **Step 4: Run** — Expected: PASS; whole suite green.
- [ ] **Step 5: Commit** `git commit -m "Add worker loop and prove a killed worker's step resumes on another worker"`

### Task 4: Analyte table from NidaanKosha

**Files:**
- Create: `careledger/data/__init__.py`, `careledger/data/nidaankosha.py`, `data/analytes.csv`, `data/LICENSE`, `data/README.md`, `tests/data/test_analytes.py`

**Interfaces:**
- Produces: `fetch_shards(out_dir: Path) -> list[Path]` (HF `ekacare/NidaanKosha-100k-V1.0`, both parquet shards, into `data/raw/nidaankosha/`); `analyte_stats(parquet_paths: list[Path], top_n: int = 40) -> list[dict]` grouping by `loinc` and returning `loinc, rows, top_names (5 most common test_name), top_unit, unit_share, p05, p50, p95` of numeric values in `top_unit`; CLI `python -m careledger.data.nidaankosha` writes `data/raw/nidaankosha/analyte_stats.csv`.
- Produces: `data/analytes.csv` (committed, curated by hand from the stats): columns `key, display_name, loinc, loinc_verified, unit, decimals, ref_low, ref_high, sample_low, sample_high, aliases` (aliases `|`-separated, from top_names). 18 analytes chosen for parents' common panels: HbA1c, fasting glucose, PP glucose, total cholesterol, HDL, LDL, triglycerides, creatinine, urea, uric acid, TSH, free T4, haemoglobin, WBC, platelets, vitamin D (25-OH), vitamin B12, ALT (SGPT). `loinc_verified` is `false` for all: hand-verification against LOINC is a step 3 task (design §3), and nothing may normalise on these codes before then.
- Produces: `careledger.data.load_analytes(path=Path("data/analytes.csv")) -> list[Analyte]` (frozen dataclass of the columns).

- [ ] **Step 1: Write failing tests:**
  - `test_analytes_csv_loads_18_unique_keys`.
  - `test_ranges_are_sane` — every row: `sample_low < ref_low <= ref_high < sample_high` is NOT required (some analytes are one-sided); required: `sample_low < sample_high`, `decimals in {0,1,2}`, `unit` non-empty, `loinc_verified is False`.
  - `test_analyte_stats_on_fixture` — a 6-row in-memory parquet (two LOINCs, mixed units, one non-numeric value) → two groups; `top_unit` is the majority unit; non-numeric values ignored; `p50` correct.
- [ ] **Step 2: Run** `uv run pytest tests/data -q` — Expected: FAIL.
- [ ] **Step 3: Implement** `nidaankosha.py`; run the CLI on the real shards; curate `analytes.csv` from `analyte_stats.csv` (units and sample ranges from p05/p95, reference ranges as commonly printed by Indian labs for adults; aliases from `top_names`). `data/LICENSE` = CC BY-SA 4.0 with attribution to EkaCare NidaanKosha-100k and LOINC (design §3). `data/README.md` states how the table was made and that LOINC codes are unverified until step 3.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Derive the synthetic analyte table from NidaanKosha-100k statistics"`

### Task 5: Synthetic report generator with signed QR

**Files:**
- Create: `careledger/sources/__init__.py`, `careledger/sources/qr.py`, `careledger/generator/__init__.py`, `careledger/generator/layouts.py`, `careledger/generator/render.py`, `careledger/generator/cli.py`, `tests/sources/test_qr.py`, `tests/generator/test_generator.py`

**Interfaces:**
- Produces in `qr.py`: `QR_PREFIX = "CLSYN1"`; `sign_payload(report_id: str, page_no: int, secret: bytes) -> str` → `f"CLSYN1|{report_id}|{page_no}|{sig}"` with `sig` = first 32 hex chars of HMAC-SHA256 over `f"{report_id}|{page_no}"`; `verify_payload(text: str, secret: bytes) -> tuple[str, int] | None` (constant-time compare; `None` for wrong prefix, wrong field count, bad signature); `qr_png(payload: str, box_size: int = 4) -> bytes`; `decode_qr(image: PIL.Image.Image) -> list[str]` (zxing-cpp, all codes found).
- Produces in `generator`: `ReportSpec(report_id, layout, patient_name, sex, age, collection_date, report_date, rows: list[RowSpec])`, `RowSpec(analyte_key, label, value_text, unit, range_text, flag)`; `make_report(rng: random.Random, analytes, layout: str, patient) -> ReportSpec` (values drawn uniformly in `[sample_low, sample_high]` rounded to `decimals`; flag `H`/`L` when outside `ref_low/ref_high`); `render_pdf(spec, out_path: Path, secret: bytes) -> Path` (HTML → Playwright PDF; watermark "SYNTHETIC"; lab "CareLedger Test Laboratory — SYNTHETIC"; QR bottom-right of every page, ≥ 2 cm square); `ground_truth(spec) -> dict`; CLI `python -m careledger.generator.cli --n 10 --seed 1 --out var/synthetic` writing `<report_id>.pdf` + `<report_id>.json`.
- Layouts in step 1: `"basic"` and `"dense"` (ported from `spike/render_synth.py`; the remaining fictional layouts and the held-out ones come in step 4).
- Patients: two fictional parents, "Sushila Devi" (F, 68) and "Ramesh Kumar" (M, 72).

- [ ] **Step 1: Write failing tests:**
  - `test_qr.py::test_sign_verify_roundtrip` and `test_verify_rejects_wrong_secret`, `test_verify_rejects_tampered_page_no`, `test_verify_rejects_foreign_text` (`"hello"`, `"CLSYN1|x"`).
  - `test_qr.py::test_qr_png_decodes` — `decode_qr(Image.open(BytesIO(qr_png(p))))` == `[p]`.
  - `test_generator.py::test_same_seed_same_report` — two `make_report` with `Random(7)` → equal specs.
  - `test_generator.py::test_flags_follow_reference_range` — values below `ref_low` → `"L"`, above `ref_high` → `"H"`, else `""`.
  - `test_generator.py::test_rendered_pdf_has_verifiable_qr_on_every_page` — render a dense report; for each page rendered at 200 DPI with pypdfium2, `decode_qr` finds one payload that `verify_payload` accepts with the right `report_id` and `page_no`.
  - `test_generator.py::test_values_present_in_text_layer` — every `value_text` appears as a pdfplumber word (watermark filtered as in the spike).
- [ ] **Step 2: Run** `uv run pytest tests/sources/test_qr.py tests/generator -q` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS; whole suite green.
- [ ] **Step 5: Commit** `git commit -m "Generate synthetic lab reports with a signed QR on every page"`

### Task 6: EkaCare manifest and the approved-source guard

**Files:**
- Create: `careledger/sources/manifest.py`, `careledger/sources/guard.py`, `careledger/data/ekacare.py`, `tests/sources/test_manifest.py`, `tests/sources/test_guard.py`

**Interfaces:**
- Produces in `manifest.py`: `ManifestEntry(file, dataset_index, sha256, document_type, pii_checked: bool, pii_notes: str)`; `load_manifest(path) -> dict[str, ManifestEntry]` keyed by sha256; `mark_checked(path, file: str, notes: str) -> None`. Manifest file: `data/eka_manifest.json` (committed; hashes and notes only, never images).
- Produces in `ekacare.py`: `fetch_lab_reports(out_dir: Path, manifest_path: Path, limit: int | None = None)` — downloads lab-report images (filter from the spike: `"prescription" not in t and ("lab" in t or "report" in t)`) to `data/raw/eka/eka_NNN.png`, appends manifest entries with `pii_checked=False` (keeps existing entries' checks); CLI `python -m careledger.data.ekacare fetch|mark`. The 3 spike-checked images keep `pii_checked=true` with their notes (migrate from `spike/out/eka_manifest.json`).
- Produces in `guard.py`: `Verdict(approved: bool, source: Literal["synthetic","public_dataset","none"], reason: str, detail: dict)`; `SourceGuard(secret: bytes, manifest: dict[str, ManifestEntry])` with `check(data: bytes, mime: str) -> Verdict`. Rules, in order: (1) sha256 in manifest → approved `public_dataset` only if `pii_checked`, else rejected `pii_not_checked`; (2) PDF → every page rendered at 200 DPI must carry a valid QR → `synthetic`; a page without one → `qr_missing`; (3) image → a valid QR → `synthetic`; codes found but none valid → `qr_bad_signature`; no code found → `qr_unreadable`; (4) anything else → `unsupported_type`. Reasons are exactly these strings.

- [ ] **Step 1: Write failing tests:**
  - `test_manifest.py::test_mark_checked_persists` and `test_load_keyed_by_sha256`.
  - `test_guard.py::test_generated_pdf_approved_as_synthetic`.
  - `test_guard.py::test_photo_of_synthetic_page_approved` — page image downscaled to 75 % and rotated 4°, PNG → approved.
  - `test_guard.py::test_unreadable_qr_is_rejected_not_approved` — page image downscaled to 15 % (QR unreadable) → `qr_unreadable`.
  - `test_guard.py::test_tampered_qr_rejected` — a page whose QR was made with another secret → `qr_bad_signature`.
  - `test_guard.py::test_pdf_with_one_unsigned_page_rejected` — a 2-page PDF where page 2 has no QR → `qr_missing`.
  - `test_guard.py::test_manifest_image_needs_pii_check` — bytes whose sha256 is in the manifest with `pii_checked=False` → `pii_not_checked`; flip to `True` → approved `public_dataset`.
  - `test_guard.py::test_random_png_rejected` → `qr_unreadable`; `test_text_file_rejected` → `unsupported_type`.
- [ ] **Step 2: Run** `uv run pytest tests/sources -q` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS; whole suite green.
- [ ] **Step 5: Commit** `git commit -m "Add the EkaCare manifest and the approved-source guard (signed QR or PII-checked manifest entry)"`

### Task 7: Upload intake API with users and sessions

**Files:**
- Create: `careledger/api/__init__.py`, `careledger/api/app.py`, `careledger/api/deps.py`, `careledger/intake.py`, `careledger/blobs.py`, `tests/api/test_intake.py`, `tests/api/test_auth.py`

**Interfaces:**
- Consumes: `SourceGuard`, `enqueue`, `verify_login`, schema, settings.
- Produces in `blobs.py`: `store(data_dir: Path, data: bytes) -> str` — content-addressed `blobs/<sha[:2]>/<sha>`, written atomically (temp file + `os.replace`), returns the ref; idempotent.
- Produces in `intake.py`: `IntakeResult(document_id: UUID, status: str, duplicate_of: UUID | None, reason: str | None)`; `ingest(engine, settings, guard, *, data: bytes, filename: str, mime: str, channel: str, channel_message_id: str | None, sender: str | None, user_id: int | None) -> IntakeResult`. Approved: store blob, insert document `status='received'`, `source`, `source_ok=true`, random 32-byte `hmac_key`, `duplicate_of` = the earliest *approved* document with the same sha256 (none → null), enqueue step `"pages"` unless it is a duplicate. Rejected: insert document `status='rejected'`, `source_ok=false`, `reject_reason`, **no blob stored**, no step. Concurrent duplicates: take `pg_advisory_xact_lock(hashtext(sha256))` inside the insert transaction so the second upload sees the first.
- Produces in `app.py`: `create_app(settings: Settings | None = None) -> FastAPI` with session middleware (`itsdangerous`-signed cookie via Starlette `SessionMiddleware`, secret `SESSION_SECRET`); routes `POST /api/login {name,password}` → 200 `{user}` / 401; `POST /api/logout`; `GET /api/me`; `POST /api/documents` (multipart `file`; login required → 401 otherwise) → 201 `{document_id, status, duplicate_of, reason}` for approved or duplicate, 422 with the same body for guard rejections, 400 `{"reason": "empty_file"|"too_large"|"unsupported_type"}` before any storage; `GET /api/documents` → newest first `[{id, status, source, reject_reason, duplicate_of, received_at, uploaded_by}]`. Max upload `MAX_UPLOAD_BYTES = 20 * 1024 * 1024`; accepted mimes `application/pdf`, `image/png`, `image/jpeg` (checked by magic bytes, not the client's header).

- [ ] **Step 1: Write failing tests:**
  - `test_auth.py::test_login_logout_me` and `test_upload_requires_login`.
  - `test_intake.py::test_synthetic_pdf_creates_document_and_queues_pages` — 201, document `received`, blob file exists, one `steps` row `pages` `queued`.
  - `test_intake.py::test_unapproved_image_is_rejected_and_not_stored` — 422 `qr_unreadable`, document `rejected`, no blob, no step.
  - `test_intake.py::test_same_file_twice_links_duplicate` — second upload 201 with `duplicate_of` = first id, no second `pages` step, one blob on disk.
  - `test_intake.py::test_concurrent_duplicate_uploads_link` — two threads call `ingest` with the same bytes at once → exactly one has `duplicate_of=None`, the other points to it.
  - `test_intake.py::test_bad_uploads_rejected_before_storage` — empty file → 400 `empty_file`; 20 MB + 1 → 400 `too_large`; `.txt` bytes sent as `application/pdf` → 400 `unsupported_type`; in all three no document row, no blob.
  - `test_intake.py::test_list_documents_newest_first`.
- [ ] **Step 2: Run** `uv run pytest tests/api -q` — Expected: FAIL.
- [ ] **Step 3: Implement**; `python -m careledger.api` runs uvicorn on 127.0.0.1:8000 after `migrate` + `seed_users`.
- [ ] **Step 4: Run** — Expected: PASS; whole suite green.
- [ ] **Step 5: Commit** `git commit -m "Add upload intake: login, approved-source check, content-addressed blobs, duplicate links, first step queued"`

### Task 8: Developer docs and decisions

**Files:**
- Modify: `README.md` (how to run: env, `uv sync`, start Postgres via `python -m careledger.devdb`, migrate, generate reports, run API and worker, run tests), `docs/decisions/README.md` (append), `docs/showcase-notes.md` (capture items)
- Create: `careledger/devdb.py` (starts/stops the pgserver dev database under `var/pg` and prints `DATABASE_URL`)

- [ ] **Step 1:** `careledger/devdb.py` — `python -m careledger.devdb start|stop|url`.
- [ ] **Step 2:** Decisions: 042 embedded Postgres via pgserver for dev/test (Docker engine unavailable on the host; Compose in step 6); 043 QR payload format and libraries (qrcode + zxing-cpp; signature over report id + page; accident guard); 044 analyte table from NidaanKosha statistics, LOINC unverified until step 3; 045 rejected uploads keep a document row without the file.
- [ ] **Step 3: Verify** a manual end-to-end: start devdb, generate 2 reports, start API, `curl` login + upload one PDF and one random PNG; expect 201 and 422; `run_once` the worker → the `pages` step's first attempt ends `error` with `pages: step 2` and the step is re-queued with a 10 s backoff (expected in step 1). Record the transcript in `docs/spikes/2026-12-17-step1-smoke.md`.
- [ ] **Step 4: Run** `uv run pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** `git commit -m "Document how to run step 1 and record its decisions"`
