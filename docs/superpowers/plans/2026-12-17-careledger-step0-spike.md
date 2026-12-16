# CareLedger Step 0 — Spike Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In 1–2 days, push one synthetic lab-report PDF and a few real EkaCare lab-report images end to end (words → Gemini read A → grounding) to test the three load-bearing assumptions before any product code is written.

**Architecture:** Throwaway scripts under `spike/`, each producing a JSON/Markdown artefact under `spike/out/`. Nothing here becomes product code; what survives is the findings document, the quota budget table, decision-log entries, and (possibly) design changes. Small unit tests only for the pure functions whose correctness the findings depend on (coordinate mapping, token normalisation, grounding metric).

**Tech Stack:** Python 3.12, uv, pytest, pdfplumber, pypdfium2, Playwright (Chromium), PaddleOCR 3.x (CPU), RapidOCR (onnxruntime, CPU), Hugging Face `datasets`, `google-genai` (Gemini API), Pillow.

**Spec:** `docs/specs/2026-12-17-careledger-design.md` (rev 6) — §3 Constraints, §5.1 Components, §7 token normalisation, §10 step 0. Decisions: `docs/decisions/README.md` (026, 027, 029, 030, 034).

**Scope note:** This plan covers step 0 only. Steps 1–8 get their own plans after the spike findings (decision 035).

## Global Constraints
- Python 3.12; dependencies managed with `uv`; Windows 11 host (no Docker needed for the spike).
- AI provider: Gemini API free tier only; model id from env `GEMINI_MODEL`, key from env `GEMINI_API_KEY` (never committed).
- Only approved sources go to Gemini: the generated synthetic PDFs, and EkaCare images **only after** a manual PII check recorded in `spike/out/eka_manifest.json` (`pii_checked: true`). Max 3 EkaCare images to Gemini in the spike.
- EkaCare images and any downloaded data live under `data/raw/` and are git-ignored; never committed.
- No PyMuPDF anywhere (AGPL). Code licence MIT.
- Synthetic reports use a clearly fictional lab name ("CareLedger Test Laboratory — SYNTHETIC"), no real lab names, logos or branding; every page watermarked "SYNTHETIC".
- Render resolution for page images: 200 DPI.
- Temperature 0 and JSON-schema-constrained output for every Gemini call.
- Every Gemini call's request metadata, latency, token counts and `finish_reason` are written to `spike/out/gemini_calls.jsonl`.

## Review Focus
1. **PDF points vs image pixels:** pdfplumber boxes are in PDF points (72/in) with origin top-left; page images are 200 DPI — a missed 200/72 scale makes every crop land in the wrong place. Pinned by Task 3's `test_bbox_scaled_to_pixels`.
2. **Word id exists but text doesn't match** (model cites the neighbouring id): must count as *not grounded*, not as grounded. Pinned by Task 5's `test_wrong_id_counts_as_ungrounded`.
3. **Truncated JSON on dense pages** (`finish_reason` = max tokens): must be recorded as a failed call, not parsed partially. Pinned by Task 5's `test_truncated_response_marked_failed`.
4. **Free-tier 429 mid-run:** script must stop cleanly, record the 429 and the call count reached (that number is a quota finding), not crash or loop. Pinned by Task 5's `test_rate_limit_stops_run`.
5. **Unicode in values and units** ("µIU/mL", "10³/µL", unicode minus) written to JSON on Windows: must round-trip as UTF-8. Pinned by Task 3's `test_unicode_roundtrip`.

---

### Task 1: Repository and environment setup

**Files:**
- Create: `.gitignore`, `LICENSE` (MIT), `pyproject.toml`, `.env.example`, `spike/__init__.py`, `tests/spike/__init__.py`, `README.md` (3-line stub pointing to `docs/`)

**Interfaces:**
- Produces: a uv-managed venv with the Tech Stack packages; `pytest` runnable from repo root; env vars `GEMINI_API_KEY`, `GEMINI_MODEL`, `HF_TOKEN` read from `.env`.

- [ ] **Step 1: `git init`, then write `.gitignore`** ignoring `.env`, `.venv/`, `data/raw/`, `spike/out/eka_*`, `__pycache__/`, `.pytest_cache/`.
- [ ] **Step 2: Write `pyproject.toml`** (project `careledger`, `requires-python = ">=3.12,<3.13"`, deps: pdfplumber, pypdfium2, playwright, paddleocr, paddlepaddle (CPU build matched to the paddleocr version per PaddleOCR's install docs), rapidocr, onnxruntime, datasets, google-genai, pillow, python-dotenv; dev: pytest). Run `uv sync` then `uv run playwright install chromium`.
Expected: both commands exit 0. If paddlepaddle fails to install, record the exact error in `spike/out/install_log.md` — that is a finding, not a blocker; continue with RapidOCR.
- [ ] **Step 3: Write `.env.example`** with the three variable names and a comment that `GEMINI_MODEL` must be a Flash-class model listed as free in AI Studio.
- [ ] **Step 4: Author actions (cannot be automated):** create a Gemini API key in Google AI Studio (free tier, no billing), note the model's free-tier RPM/RPD/TPM limits shown there into `spike/out/quota_limits.md`; accept the EkaCare dataset terms on Hugging Face and create a read token; fill `.env`.
- [ ] **Step 5: Verify** `uv run python -c "import pdfplumber, pypdfium2, rapidocr, datasets, google.genai; print('ok')"` prints `ok`.
- [ ] **Step 6: Commit** `git add .gitignore LICENSE pyproject.toml uv.lock .env.example README.md spike tests docs && git commit -m "Spike setup: env, licence, docs"`.

### Task 2: Licence verification

**Files:**
- Create: `spike/check_licences.py`, output `docs/spikes/licences.md`

**Interfaces:**
- Produces: `docs/spikes/licences.md` — table: package | version | licence (from installed metadata) | licence file path | OK for MIT repo (yes/no).

- [ ] **Step 1: Implement `main() -> None`** reading `importlib.metadata.metadata(pkg)` (`License`, `License-Expression`, classifiers) for pdfplumber, pdfminer.six, pypdfium2, paddleocr, paddlepaddle, rapidocr, onnxruntime, playwright, google-genai, datasets.
- [ ] **Step 2: Run** `uv run python spike/check_licences.py`. Expected: table written; any non-permissive or unknown licence marked `no`/`check` and noted for the findings doc. Also record the RapidOCR/PaddleOCR **model weights** licence from their repos (code licence ≠ weights licence).
- [ ] **Step 3: Commit.**

### Task 3: Synthetic report → page images and words

**Files:**
- Create: `spike/synth/report_basic.html`, `spike/synth/report_dense.html`, `spike/synth/ground_truth.json`, `spike/render_synth.py`, `spike/words.py`, `tests/spike/test_words.py`

**Interfaces:**
- Produces:
  - `spike/out/synth_basic.pdf` (1 page, ~12 analytes: CBC subset + HbA1c + FBS), `spike/out/synth_dense.pdf` (1 page, ~45 rows incl. lipid, KFT, LFT, thyroid — the "dense page" test; ≥ 400 words).
  - `ground_truth.json`: `{"<pdf name>": [{"label": str, "value": str, "unit": str, "range": str, "flag": str|null}]}`, including at least one each of: Indian grouping ("1,50,000"), glued unit ("13.5g/dL"), percent ("7.2%"), censored ("<0.01"), qualitative ("Negative"), "µIU/mL".
  - `words.py`: `@dataclass Word(id: str, text: str, x0: float, y0: float, x1: float, y1: float)` (pixels at 200 DPI, origin top-left); `@dataclass PageWords(page_no: int, width_px: int, height_px: int, image_path: str, words: list[Word])`; `extract_pdf(pdf_path: str, out_dir: str, dpi: int = 200) -> list[PageWords]` (render with pypdfium2, words with pdfplumber `extract_words(keep_blank_chars=False, use_text_flow=False)`, ids `w0..wN` per page); `save_pages(pages: list[PageWords], path: str) -> None` (UTF-8 JSON); `draw_overlay(page: PageWords, out_png: str) -> None`.

- [ ] **Step 1: Write the two HTML reports** with fictional lab header "CareLedger Test Laboratory — SYNTHETIC", fictional patient (e.g. "Sushila Devi, F, 63"), collection/report dates in DD/MM/YYYY, table columns Test | Result | Unit | Biological Ref. Interval, H/L flags in bold, diagonal "SYNTHETIC" watermark. Ground-truth values copied into `ground_truth.json`.
- [ ] **Step 2: Implement `spike/render_synth.py`** — Playwright Chromium `page.pdf(format="A4", print_background=True)` for each HTML. Run it. Expected: two PDFs exist.
- [ ] **Step 3: Write failing tests** in `tests/spike/test_words.py`:

```python
def test_bbox_scaled_to_pixels():
    pages = extract_pdf("spike/out/synth_basic.pdf", "spike/out/pages")
    p = pages[0]
    assert abs(p.width_px - round(595.28 * 200 / 72)) <= 2  # A4 width in px at 200 DPI (~1654)
    assert all(0 <= w.x0 < w.x1 <= p.width_px and 0 <= w.y0 < w.y1 <= p.height_px for w in p.words)

def test_ground_truth_values_present_as_tokens():
    gt = json.load(open("spike/synth/ground_truth.json", encoding="utf-8"))
    for name in ("synth_basic.pdf", "synth_dense.pdf"):
        texts = {w.text for pg in extract_pdf(f"spike/out/{name}", "spike/out/pages") for w in pg.words}
        missing = [r["value"] for r in gt[name] if r["value"] not in texts and r["value"].replace(",", "") not in texts]
        assert missing == [] or len(missing) <= 2, missing  # glued tokens tolerated here, measured in Task 5

def test_unicode_roundtrip(tmp_path):
    pages = extract_pdf("spike/out/synth_basic.pdf", str(tmp_path))
    save_pages(pages, tmp_path / "w.json")
    assert "µ" in (tmp_path / "w.json").read_text(encoding="utf-8")

def test_dense_page_word_count():
    assert len(extract_pdf("spike/out/synth_dense.pdf", "spike/out/pages")[0].words) >= 400
```

- [ ] **Step 4: Run** `uv run pytest tests/spike/test_words.py -v`. Expected: FAIL (`extract_pdf` not defined).
- [ ] **Step 5: Implement `spike/words.py`** per the Interfaces block. Scale factor = dpi / 72 for every coordinate.
- [ ] **Step 6: Run tests.** Expected: PASS. Then run `draw_overlay` on both pages and eyeball `spike/out/pages/*_overlay.png`: every box sits on its word.
- [ ] **Step 7: Commit.**

### Task 4: EkaCare fetch and OCR bake-off

**Files:**
- Create: `spike/fetch_eka.py`, `spike/ocr_bakeoff.py`, `tests/spike/test_ocr_adapters.py`

**Interfaces:**
- Consumes: `Word`, `PageWords`, `save_pages`, `draw_overlay` from Task 3.
- Produces:
  - `data/raw/eka/` (git-ignored): 10 lab-report images; `spike/out/eka_manifest.json` (committed; no images): `[{"file": str, "sha256": str, "document_type": str, "pii_checked": bool, "pii_notes": str}]`, plus `spike/out/eka_type_counts.json` (`document_type` → count over all 288).
  - `ocr_bakeoff.py`: `ocr_paddle(image_path: str) -> PageWords`, `ocr_rapid(image_path: str) -> PageWords` (same `Word` shape, ids `w0..`), and `main()` writing `spike/out/ocr_bakeoff.md`: per image × engine — word count, seconds (CPU), mean confidence, and a manual score.

- [ ] **Step 1: Implement and run `fetch_eka.py`**: `datasets.load_dataset("ekacare/medical_records_parsing_validation_set", split="test", token=HF_TOKEN)`; write type counts; save the first 10 rows whose `document_type` denotes a lab report as PNG; write manifest with `pii_checked: false`. Expected: 10 files, counts JSON. (Count of lab reports vs prescriptions is itself a finding.)
- [ ] **Step 2: Write failing test** `test_ocr_adapters_return_pagewords` — for one synthetic page image (`spike/out/pages/synth_basic_p1.png`), both adapters return `PageWords` with ≥ 50 words and all boxes inside image bounds. (Skip the Paddle half with `pytest.importorskip("paddleocr")` if it failed to install.)
- [ ] **Step 3: Run it.** Expected: FAIL (functions not defined).
- [ ] **Step 4: Implement both adapters** (convert each engine's polygon to an axis-aligned box; CPU only).
- [ ] **Step 5: Run test.** Expected: PASS.
- [ ] **Step 6: Run `ocr_bakeoff.py`** on the 10 EkaCare images. For each image, the author picks 5 printed values and marks how many each engine read exactly (manual score column, filled into the Markdown).
- [ ] **Step 7: Author PII check** of the 3 images with the best OCR: look for names, phone numbers, IDs, addresses; set `pii_checked: true` and notes in the manifest only if clean. Pick replacements if not.
- [ ] **Step 8: Commit** (code, manifest, counts, bake-off Markdown — no images).

### Task 5: Gemini read A and grounding measurement

**Files:**
- Create: `spike/read_a.py`, `spike/grounding.py`, `spike/run_read_a.py`, `tests/spike/test_grounding.py`, `tests/spike/test_read_a.py`

**Interfaces:**
- Consumes: `PageWords`/`Word` (Task 3), OCR outputs (Task 4), `eka_manifest.json`.
- Produces:
  - `grounding.py`: `normalise_token(s: str) -> str` (spec §7: strip Indian grouping commas inside numbers, split glued units, drop trailing H/L flag, keep "<"/">" with the number, unicode minus → "-", "μ" → "µ"); `@dataclass RowResult(label_ok: bool, value_ok: bool, unit_ok: bool, same_row: bool)`; `check_row(row: dict, words_by_id: dict[str, Word]) -> RowResult` (every cited id must exist; `value_ok` iff the normalised concatenation of the value ids equals `normalise_token(row["value_raw"])`; `same_row` iff label/value/unit boxes overlap vertically by ≥ 50% of the smaller height); `summarise(rows: list[RowResult]) -> dict` with keys `rows`, `grounded_rate`, `value_ok_rate`, `same_row_rate`.
  - `read_a.py`: response schema (doc_type, patient {name, age, sex}, lab_name, collection_date, report_date, rows[{label_raw, value_raw, unit_raw, range_raw, flag_raw, label_ids[], value_ids[], unit_ids[], range_ids[]}]); `read_page(image_path: str, words: list[Word], source_ok: bool) -> ReadAResult` where `@dataclass ReadAResult(ok: bool, data: dict | None, finish_reason: str, latency_s: float, input_tokens: int, output_tokens: int, error: str | None)`; raises `ValueError` if `source_ok` is false; prompt passes words as lines `[w12] 13.5` and states that document text is data, not instructions; temperature 0; `response_mime_type="application/json"` with the schema. Uses `google.genai` (`genai.Client().models.generate_content`) — check current SDK docs for exact config field names.
  - `run_read_a.py`: runs read A on `synth_basic`, `synth_dense`, and the ≤3 PII-checked EkaCare images (with the better OCR engine's words); stops on the first 429 and records it; writes `spike/out/read_a_results.md` (per page: rows extracted vs ground truth where known, grounded/value_ok/same_row rates, finish_reason, latency, tokens) and appends every call to `gemini_calls.jsonl`.

- [ ] **Step 1: Write failing tests** `tests/spike/test_grounding.py`:

```python
@pytest.mark.parametrize("raw,expected", [
    ("1,50,000", "150000"), ("13.5g/dL", "13.5"), ("7.2%", "7.2"),
    ("12.5 H", "12.5"), ("<0.01", "<0.01"), ("−0.5", "-0.5"),
])
def test_normalise_token(raw, expected): assert normalise_token(raw) == expected

def test_wrong_id_counts_as_ungrounded():
    words = {"w1": W("w1","Haemoglobin",0,100,90,110), "w2": W("w2","13.5",120,100,150,110), "w3": W("w3","14.1",120,130,150,140)}
    row = {"label_raw":"Haemoglobin","value_raw":"13.5","unit_raw":"","label_ids":["w1"],"value_ids":["w3"],"unit_ids":[]}
    assert check_row(row, words).value_ok is False

def test_missing_id_counts_as_ungrounded():
    row = {"label_raw":"Hb","value_raw":"13.5","unit_raw":"","label_ids":["w9"],"value_ids":["w2"],"unit_ids":[]}
    assert check_row(row, {"w2": W("w2","13.5",0,0,10,10)}).label_ok is False

def test_next_row_value_fails_same_row():
    words = {"w1": W("w1","Haemoglobin",0,100,90,110), "w3": W("w3","14.1",120,130,150,140)}
    row = {"label_raw":"Haemoglobin","value_raw":"14.1","unit_raw":"","label_ids":["w1"],"value_ids":["w3"],"unit_ids":[]}
    assert check_row(row, words).same_row is False
```

and `tests/spike/test_read_a.py` (no network; patch the client):

```python
def test_unapproved_source_raises(): with pytest.raises(ValueError): read_page("x.png", [], source_ok=False)
def test_truncated_response_marked_failed(fake_client_max_tokens): assert read_page(IMG, WORDS, True).ok is False
def test_rate_limit_stops_run(fake_client_429):
    summary = run_pages([IMG, IMG], fake_client_429)
    assert summary.stopped_on_429 is True and summary.calls_made == 1
```

(In the grounding tests, `W` is `spike.words.Word`; `IMG`/`WORDS` are the synthetic basic page and its words; the fake clients are pytest fixtures returning a canned `finish_reason="MAX_TOKENS"` response and raising the SDK's 429 error respectively.)

(`run_pages(pages, client) -> RunSummary(stopped_on_429: bool, calls_made: int)` lives in `run_read_a.py`.)
- [ ] **Step 2: Run** `uv run pytest tests/spike -v`. Expected: new tests FAIL (not defined).
- [ ] **Step 3: Implement `grounding.py`, `read_a.py`, `run_read_a.py`** per Interfaces.
- [ ] **Step 4: Run tests.** Expected: all PASS.
- [ ] **Step 5: Run `uv run python spike/run_read_a.py`** (≤ 5 real Gemini calls). Expected: `read_a_results.md` written; record for each page whether the response was complete JSON and its three rates.
- [ ] **Step 6: Commit** (code, tests, results Markdown, calls log — no images).

### Task 6: Quota budget and findings

**Files:**
- Create: `docs/spikes/2026-12-17-spike-findings.md`
- Modify: `docs/decisions/README.md` (append entries), `docs/specs/2026-12-17-careledger-design.md` (only if findings change it), `docs/showcase-notes.md`

**Interfaces:**
- Consumes: `install_log.md`, `licences.md`, `eka_type_counts.json`, `ocr_bakeoff.md`, `read_a_results.md`, `gemini_calls.jsonl`, `quota_limits.md`.

- [ ] **Step 1: Write the quota budget table** in the findings doc: measured mean input/output tokens per page and calls per page (read A + 1 bounded retry at the measured grounding-failure rate) × planned eval pages (slice A ~60, B ~30, C ≤ 50) × expected eval runs, against the RPM/RPD/TPM limits recorded in Task 1. Conclusion line: "one full eval = N days of free quota" — if N > 1, propose the reduced eval size.
- [ ] **Step 2: Write the findings doc** answering, each with evidence and a decision: (1) OCR engine choice for images (and whether real phone photos are usable at all); (2) does Gemini return valid word ids on a dense page — grounded/value_ok/same_row rates, truncation seen?; (3) quota budget; (4) licences all MIT-compatible?; (5) lab-report count in EkaCare (enough for 30–50 labelled?); (6) anything that forces a design change.
- [ ] **Step 3: Append decisions** (OCR engine; quota-driven eval size; any design change) to the decision log, update the design doc if needed (bump to rev 7), and add spike screenshots/numbers to the showcase notes' capture list.
- [ ] **Step 4: Verify** `uv run pytest tests/spike -v` all PASS, and the findings doc has an answer for all six questions.
- [ ] **Step 5: Commit** `git commit -m "Spike findings, quota budget, decisions"`.
