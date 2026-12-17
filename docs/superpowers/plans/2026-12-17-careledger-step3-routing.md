# CareLedger Step 3 — Read B, Normalisation, Validators, Routing, Layout Trust and Trace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every extracted fact gets every gate of design §7 computed and recorded; a fact that passes all of them on a text-layer page of a trusted layout is auto-accepted (labelled "auto-checked" everywhere, never in the brief), everything else goes to review with the failing gates spelled out; a per-document trace shows each step attempt, each Gemini call and each fact's gates.

**Architecture:** Three pure modules — `readb.py` (a deterministic table parser with its own row clustering, independent of grounding), `normalise.py` (exact alias → LOINC, value type, unit table, canonical value) and `validate.py` (plausibility, printed flag vs printed range, dates) — feed one `route.py` that computes the gate set and the status. Routing runs as a new `route` step after `extract`, and again when a person assigns the patient or a layout's trust changes. Layout trust (pulled forward from step 5, see ruling) is a fingerprint per report with a verified-clean counter, revoked by any correction.

**Tech Stack:** Python 3.12 (pure functions + the existing runner), FastAPI, Postgres; React UI (trace screen, gate display in Review, "auto-checked" badges).

**Spec:** `docs/specs/2026-12-17-careledger-design.md` (rev 7) — §5 steps 6–8 and 12, §6 (`facts.read_b`, `gates`, `layouts`), §7 (auto-accept requires ALL gates; always-review list; text from the evidence), §8, §2 goal 9 (per-document trace), §10 step 3. Decisions 007, 017, 027, 030, 031, 041, 049.

**Scope note:** Step 3 builds read B, normalisation, validators, routing, layout trust and the trace. Report grouping across documents, duplicates/amendments and patient *resolution from headers* stay in step 5; until then "patient resolved" means a person assigned the patient, and "grouping certain" is true for one-report-per-document (047).

## Global Constraints
- Everything from steps 1–2b holds.
- **Auto-accept requires ALL gates (design §7):** approved source · grounded · read B agrees · exact alias LOINC (verified code) · unit valid · value plausible · printed flag consistent · layout trusted · patient resolved · report grouping certain · text-layer page. **Images never auto-accept.**
- **Always review:** images, abnormal values (printed flag H/L, or outside the printed range), censored values (`<0.01`), qualitative values, untrusted layout, unknown analyte, patient or grouping ambiguity, low OCR confidence.
- Only LOINC codes with `loinc_verified = true` may be used for normalisation. Verification is by checking each code's long common name on loinc.org, recorded in `data/analytes.csv` and `data/README.md`.
- Gates are recorded per fact as `{name: {"result": "pass"|"fail"|"n/a", "detail": ...}}`; routing never deletes a gate result, it re-computes all of them.
- No Gemini calls in tests.

## Review Focus
1. **Read B and read A agree only by coincidence** (both pick the wrong row): impossible by construction only if read B clusters rows independently — read B must not use read A's ids or grounding's slopes. Pinned by Task 1's `test_readb_never_imports_grounding_or_read_a` and `test_readb_rows_from_geometry_only`.
2. **An abnormal or censored value on a trusted layout with every other gate green:** goes to review, never auto-accepted. Pinned by Task 4's `test_abnormal_value_always_reviewed`.
3. **A correction on a trusted layout:** revokes trust immediately, and facts already auto-accepted on that layout but not yet verified go back to review. Pinned by Task 5's `test_correction_revokes_trust_and_requeues`.
4. **A unit the table does not know or a value outside plausible bounds:** review with the gate named, never coerced. Pinned by Task 3's `test_unknown_unit_fails` and `test_implausible_value_fails`.
5. **The same analyte printed under different names** (`Urea`, `Blood Urea`): one LOINC, one timeline series; an alias not in the table is a *suggestion* only and fails the gate. Pinned by Task 2's `test_alias_exact_match_only` and Task 6's `test_timeline_groups_by_loinc`.

---

### Task 1: Read B — deterministic table parser for text-layer pages

**Files:** Create `careledger/readb.py`, `tests/test_readb.py`

**Interfaces:**
- `ReadBRow(label: str, value: str, unit: str, range: str, flag: str, word_ids: list[str])`; `parse_table(words: list[Word], *, page_width: int) -> list[ReadBRow]` — cluster words into lines by vertical overlap (its own clustering: sort by `cy`, join a word to the current line if its vertical overlap with the line's median band ≥ 0.6), detect column bands from the header row (`Test`, `Result`, `Unit`, `Biological Ref. Interval` / `Reference Range` / `Range`) or, without a header, from x-gaps in the value column, then read each line into cells; a value cell's flag (`H`/`L`/`*`) is split off.
- `agree(read_a_row: dict, read_b_rows: list[ReadBRow]) -> tuple[bool, str]` — true when a read B row has the same normalised label (casefold, collapsed spaces) and exactly equal normalised value and unit; the detail names what differed.
- Read B runs only on `word_source = 'text_layer'` pages; images get `read_b_agrees: n/a` (decision 027).

- [ ] **Step 1: Failing tests:** `test_parses_generated_basic_and_dense` (for 20 generated reports across both layouts: every ground-truth row is parsed with exact value, unit and range); `test_flag_split_from_value` (`7.8 H` → value `7.8`, flag `H`); `test_section_rows_ignored` (a row with only a label is not a result); `test_readb_rows_from_geometry_only` (shuffling word ids does not change the parsed rows); `test_readb_never_imports_grounding_or_read_a` (module source has no `grounding` / `read_a` import); `test_agree_reports_difference`.
- [ ] **Step 2–4:** run (FAIL) → implement → run (PASS).
- [ ] **Step 5: Commit** `git commit -m "Add read B: a deterministic table parser with its own row clustering"`

### Task 2: LOINC verification and normalisation

**Files:** Create `careledger/normalise.py`, `data/units.csv`, `tests/test_normalise.py`; Modify `data/analytes.csv` (`loinc_verified`, `loinc_name`), `data/README.md`, `careledger/data/__init__.py` (load the new columns)

**Interfaces:**
- Verify each of the 18 LOINC codes against loinc.org (long common name, property, system, scale); set `loinc_verified=true` and record `loinc_name` only for codes that match the analyte as printed by Indian labs; anything ambiguous stays `false` with a note.
- `data/units.csv`: `analyte_key, unit_printed, factor, canonical_unit` — hand-written: mg/dL ↔ mg/dl ↔ MG/DL (factor 1), g/dL ↔ gm/dl ↔ gm% (1), lakhs/cumm ↔ lakh/cmm ↔ 10^5/µL (1) and `/cumm` platelet counts (×1e-5 → lakhs/cumm), cells/cumm ↔ /cumm ↔ /µL ↔ cells/µL (1), µIU/mL ↔ uIU/mL ↔ mIU/L (1), %, ng/mL, ng/dL, pg/mL, U/L ↔ IU/L. No conversion between mass and molar units in step 3 (unknown → gate fails).
- `Normalised(analyte_key, loinc, value_type: numeric|censored|qualitative|range, value_num: float | None, unit_canonical, value_canonical: float | None, reasons: list[str])`; `normalise(label_text: str, value_raw: str, unit_text: str, analytes, units) -> Normalised` — exact alias match (casefold, collapsed whitespace, trailing `*` and `:` stripped) → analyte; otherwise `unknown_analyte` with up to 3 fuzzy *suggestions* in `reasons` (never used); unit via the table for that analyte, else `unknown_unit`; `<0.01` → censored; `Negative`/`Positive`/`Nil` → qualitative; numeric via `grounding.normalise_token`.

- [ ] **Step 1: Failing tests:** `test_all_verified_codes_have_names`; `test_alias_exact_match_only` (`Blood Urea` and `UREA` → `urea`; `Blood Urea Nitrogen` → unknown with suggestion, never mapped); `test_unit_aliases_and_factors` (`/cumm` platelets 250000 → 2.5 lakhs/cumm); `test_unknown_unit_fails` (`mmol/L` for glucose → `unknown_unit`); `test_value_types` (`<0.01` censored, `Negative` qualitative, `4.5-11.0` range).
- [ ] **Step 2–4:** run (FAIL) → verify codes (web) and implement → run (PASS).
- [ ] **Step 5: Commit** `git commit -m "Verify the analyte LOINC codes and normalise labels, units and value types"`

### Task 3: Validators

**Files:** Create `careledger/validate.py`, `tests/test_validate.py`

**Interfaces:** `Check(result: "pass"|"fail"|"n/a", detail: str)`; `plausible(n: Normalised, analyte) -> Check` — canonical value within hard bounds per analyte (`plausible_low/high` columns added to `analytes.csv`, wide physiological limits, e.g. HbA1c 2–20 %, platelets 0.05–15 lakhs/cumm); `flag_consistent(value_num, flag_raw, range_raw) -> Check` — parse the printed range (`a - b`, `< b`, `> a`), compute H/L, compare with the printed flag (missing printed flag + out of range → fail "unflagged abnormal"); `abnormal(value_num, range_raw, flag_raw) -> bool`; `date_ok(collection, report) -> Check` (collection ≤ report ≤ today, not before 1990).

- [ ] **Step 1: Failing tests:** `test_implausible_value_fails`; `test_flag_consistency` (table of printed range/flag/value cases); `test_unflagged_abnormal_fails`; `test_dates`.
- [ ] **Step 2–4:** run (FAIL) → implement → run (PASS).
- [ ] **Step 5: Commit** `git commit -m "Add validators: plausibility, printed flag against printed range, dates"`

### Task 4: Routing — all gates, one decision

**Files:** Create `careledger/route.py`, `migrations/versions/0004_routing.py`, `tests/test_route.py`; Modify `careledger/schema.py` (`facts.loinc`, `analyte_key`, `value_type`, `value_num`, `unit_canonical`, `value_canonical`, `read_b jsonb`; `layouts(fingerprint pk, clean_verified_reports int, trusted bool, revoked_at)`; `reports.layout_fingerprint`), `careledger/pipeline/extract.py` (enqueue `route`), `careledger/runner/handlers.py`

**Interfaces:**
- `GATES = ("approved_source", "grounded", "read_b_agrees", "exact_alias_loinc", "unit_valid", "value_plausible", "flag_consistent", "layout_trusted", "patient_resolved", "grouping_certain", "text_layer_page")`; `ALWAYS_REVIEW = ("image_page", "abnormal", "censored_or_qualitative", "low_ocr_confidence")`.
- `decide(gates: dict, always: dict) -> Literal["auto_accepted", "needs_review"]` — auto only if every gate is `pass` and no always-review condition holds.
- `route_report(conn, report_id) -> RouteSummary` — for each open fact (`extracted`, `needs_review`, `auto_accepted`): compute read B for its page (cached per page), normalisation, validators, layout and patient gates; write the normalised columns, `read_b`, the full `gates` (existing step-2 gates kept), status; open a review item with the failing gate names when routed to review, resolve it when auto-accepted; audit `fact.routed` with the decision and failing gates. Verified, rejected and superseded facts are never touched.
- `layout_fingerprint(words, lab_name) -> str` — sha256 of lab name + header words + column bands rounded to 2 % of page width.
- `handle_route(engine, claim)` step: fenced; runs `route_report` for the document's report.

- [ ] **Step 1: Failing tests:** `test_all_gates_recorded`; `test_auto_accept_only_when_every_gate_passes` (fixture: text-layer report, trusted layout, patient assigned, normal values → auto_accepted; then flip each gate in turn → needs_review naming that gate); `test_abnormal_value_always_reviewed`; `test_image_page_never_auto_accepts`; `test_verified_facts_untouched`; `test_route_is_idempotent`.
- [ ] **Step 2–4:** run (FAIL) → implement → run (PASS; full suite).
- [ ] **Step 5: Commit** `git commit -m "Route every fact through all gates; auto-accept only when all pass"`

### Task 5: Layout trust (pulled forward from step 5)

**Files:** Create `careledger/layouts.py`, `tests/test_layouts.py`; Modify `careledger/review.py` (verify/correct/reject/assign hooks), `careledger/api/review_routes.py`

**Interfaces:** `record_review_outcome(conn, report_id)` — when every fact of a report is verified with no correction, increment that layout's `clean_verified_reports`; at k = 3 set `trusted = true` (audit `layout.trusted`). `revoke(conn, fingerprint, reason)` — on any correction of a fact on that layout: `trusted = false`, `clean_verified_reports = 0`, `revoked_at = now()`, every `auto_accepted` fact on that layout goes back to `needs_review` with a review item `layout_trust_revoked` (audit `layout.revoked`). Assigning a patient and trusting a layout both re-run routing for the affected reports.

- [ ] **Step 1: Failing tests:** `test_trust_after_three_clean_reports`; `test_one_correction_blocks_the_count`; `test_correction_revokes_trust_and_requeues`; `test_assign_patient_reroutes`.
- [ ] **Step 2–4:** run (FAIL) → implement → run (PASS).
- [ ] **Step 5: Commit** `git commit -m "Add revocable layout trust (k=3) and re-route on trust or patient changes"`

### Task 6: Trace API, timeline by LOINC, and the UI

**Files:** Create `careledger/trace.py`, `ui/src/routes/trace.tsx`, `ui/src/routes/trace.test.tsx`, `tests/api/test_trace.py`; Modify `careledger/review.py` (`timeline` groups by `analyte_key` when present, label otherwise; facts expose `gates`), `careledger/api/models.py`, `careledger/api/review_routes.py`, `ui/src/review/FactPanel.tsx` (gate list), `ui/src/routes/inbox.tsx` (link to trace), `ui/src/routes/timeline.tsx`, regenerate `openapi.json` / `schema.d.ts`

**Interfaces:**
- `GET /api/documents/{id}/trace` → `{document, steps: [{step, status, attempts, deferrals, attempts_detail: [{attempt, started_at, ended_at, outcome, error, worker}]}], llm_calls: [{page_no, model, cache_hit, latency_s, tokens, outcome}], facts: [{id, label, value, status, gates}]}`.
- Trace screen `/documents/$documentId/trace`: steps with attempts and retry reasons, Gemini calls, and a fact × gate table (pass/fail/n-a with detail on hover and in text).
- Review's FactPanel lists failing gates in plain words; auto-accepted facts appear in the timeline hollow with "auto-checked, not yet reviewed" (existing), grouped by analyte.

- [ ] **Step 1: Failing tests:** `test_trace_lists_steps_attempts_calls_and_gates`; `test_timeline_groups_by_loinc` (`Urea` and `Blood Urea` → one series); UI `trace shows gates per fact`, `fact panel lists failing gates`.
- [ ] **Step 2–4:** run (FAIL) → implement → run (PASS; UI tests, typecheck, full pytest, e2e).
- [ ] **Step 5: Commit** `git commit -m "Add the per-document trace and show gates in review; group the timeline by analyte"`

### Task 7: End-to-end demo of auto-accept, decisions, docs

**Files:** Modify `careledger/devseed.py` (option to seed 3 clean verified reports first so a layout becomes trusted), `tests/e2e/test_review_flow.py` (second scenario), `docs/decisions/README.md` (054 layout trust pulled forward; 055 read B design; 056 unit table scope; 057 routing re-runs), `docs/showcase-notes.md`, `README.md`

- [ ] **Step 1: Failing e2e scenario:** seed and verify 3 reports of the basic layout (layout becomes trusted), assign patients, then seed a 4th with normal values → its normal facts are `auto_accepted`, shown hollow on the timeline, absent from the brief; an abnormal one is in review with "abnormal" named; correcting any fact revokes trust and the auto-accepted ones return to review.
- [ ] **Step 2–4:** implement → PASS (full suites).
- [ ] **Step 5: Commit** `git commit -m "Demonstrate auto-accept end to end and record step 3 decisions"`
