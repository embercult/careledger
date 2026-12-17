# CareLedger Step 5 — Report grouping, duplicates, amendments, patient resolution

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Documents arrive the way a family sends them:
- one PDF holding two reports;
- one report split across two photos;
- the same report forwarded twice;
- a corrected (amended) report.

Each lands as the right reports, under the right parent, with duplicates suppressed and amendments reviewed. The parent is chosen automatically only when the page itself names them unambiguously.

**Architecture:** A new pipeline step, `group`, runs after `extract` and before `route`.
- Within a document it splits pages into reports by the per-page header that read A already returns (lab, collection date, patient name).
- Across documents it computes a content signature per report:
  - an exact match suppresses the newer copy as a duplicate;
  - a near match (same lab, collection date and patient, different values) becomes an amendment, and its changed values go to review;
  - a header-only match on a page that looks like a continuation raises a "same report?" question.
- Patient resolution matches the header name against `patients.name_variants`. It counts only if the name is also found in the page's own words (grounded) and exactly one parent matches. Every automatic decision is audited, and every one can be overridden by a person.

**Tech Stack:** Python 3.12, SQLAlchemy Core, Alembic frozen-SQL migration 0006, FastAPI, React 19 + TanStack Query, Vitest, embedded Postgres.

**Spec:** `docs/specs/2026-12-17-careledger-design.md` rev 7, which this plan argues from:
- §6: `reports.content_signature`, `amends`; the fact lifecycle's `suppressed_duplicate`; regrouping sends facts back to `needs_review`.
- §7: "duplicates linked or suppressed; amendments reviewed; a re-photo with one OCR difference may look amended, which is safe because it goes to review".
- §8: "Multi-photo report / multi-report PDF → pages grouped into reports by header; 'same report?' when unsure".
- §10 step 5.
- Decisions 047 (one report per document until step 5), 054 and 057.

## Global Constraints
- A wrong patient is a critical error. Automatic assignment needs all three:
  - (a) read A's header name normalises (case, titles Mr/Mrs/Ms/Smt/Shri/Dr/Master/Baby, punctuation, spacing) to exactly one parent's variant;
  - (b) the same normalised token sequence occurs in that page's stored words;
  - (c) no other parent matches.

  Otherwise the patient question stays, with the header name shown as a hint.
- Suppression only on an exact content signature: same lab (normalised), collection date, patient and the full multiset of (label normalised, value normalised) pairs. Anything less is never suppressed, only linked or asked.
- Regrouping (merge, split, a patient change after facts were decided) returns the affected non-rejected facts to `needs_review`, audited. This is the spec's lifecycle rule; verified values go back too.
- `grouping_certain` fails while a grouping question is open on the report, and for an amendment's changed values.
- No new Gemini calls: everything works from read A's stored answer and the page words. The read A prompt and schema are unchanged.
- Every automatic grouping, suppression, amendment link and patient assignment writes an audit event with actor `worker:group` and a reason.
- Commits without any Claude attribution lines.

## Review Focus
1. **Two parents share a name variant, or the header name sits in a "Referred by" line:** must not auto-assign. Pinned by Task 1's `test_ambiguous_or_ungrounded_name_is_not_assigned`.
2. **An amended report that differs in one value is never suppressed as a duplicate.** Pinned by Task 3's `test_one_changed_value_is_an_amendment_not_a_duplicate`.
3. **A merge after some facts were verified:** they return to review and the timeline does not count them twice. Pinned by Task 4's `test_merge_returns_decided_facts_to_review`.
4. **Header-less continuation page in a multi-report PDF:** joins the report before it, never starts an empty-header report. Pinned by Task 2's `test_headerless_page_joins_previous_report`.
5. **Re-running `group` (crash, retry) is idempotent:** no second suppression, link or question. Pinned by Task 3's `test_group_step_is_idempotent`.

---

### Task 1: Patient resolution from the header

**Files:** Create `careledger/patient_match.py`; modify `careledger/pipeline/extract.py` (store the header name per page in `read_a`, as it is now), `careledger/route.py` (no change to the gate), `careledger/review.py` (`assign_patient(..., actor=...)`); test `tests/test_patient_match.py`, `tests/pipeline/test_group.py`.

**Interfaces:**
- Produces: `normalise_name(s: str) -> str`.
- Produces: `match_patient(header_name: str, page_words: list[str], patients: list[Row]) -> tuple[int | None, str]`, which returns (patient_id or None, reason).
- Produces: `assign_patient(engine, report_id, patient_id, user_id: int | None, *, actor: str = "user")`. A `user_id` of None means the worker assigned it.

- [ ] Tests:
  - `test_title_and_case_are_ignored` ("MRS. SUSHILA  DEVI" → Sushila Devi).
  - `test_ambiguous_or_ungrounded_name_is_not_assigned`: two parents share a variant → None, "ambiguous"; the name is not in the page words → None, "not on the page".
  - `test_unknown_name_is_not_assigned`.
  - `test_name_inside_referred_by_line_does_not_count`: only words on the same line as a "Patient"/"Name" label count. Use the page words' lines; the generator prints `Patient Name: …`.
- [ ] Implement. Then the `group` step (Task 2) calls it per report and audits `report.patient_assigned` with reason `header name '<x>' matches '<display>' and is on the page`.
- [ ] Commit.

### Task 2: The `group` step and splitting multi-report PDFs

**Files:**
- Migration `migrations/versions/0006_grouping.py`:
  - drop the unique index on `reports.document_id`;
  - add `reports.content_signature text`, `reports.duplicate_of uuid null`, `reports.amends uuid null`;
  - add `review_kind` values `grouping`, `amendment`;
  - add `reports.header_name text`.
- `careledger/schema.py`.
- `careledger/pipeline/extract.py`: facts are still written per page. Extract creates no report any more; it leaves `report_id` null and `group` assigns it. Alternatively, keep extract's single report and let group split it (the builder's call; record a ruling).
- Create `careledger/pipeline/group.py`.
- `careledger/runner/handlers.py`: the order becomes pages → words → extract → group → route.

**Interfaces:**
- Produces: `page_header(answer: dict) -> Header(lab, collection_date, name)`.
- Produces: `split_pages(headers: list[Header | None]) -> list[list[int]]`. A new report starts when lab, collection date or name changes from the previous page with a header. A page whose header is empty or missing joins the previous report.
- Produces: `handle_group(engine, claim) -> None`.

- [ ] Tests:
  - `test_two_reports_in_one_pdf_become_two_reports`: the generator gains `render_multi_pdf(specs)`.
  - `test_headerless_page_joins_previous_report`.
  - `test_single_report_document_unchanged` (one report, same facts as before).
  - Existing pipeline and eval tests stay green.
- [ ] Implement, then commit.

### Task 3: Content duplicates and amendments

**Files:** `careledger/pipeline/group.py`; test `tests/pipeline/test_group.py`.

**Interfaces:**
- Produces: `content_signature(lab, collection_date, patient_key, pairs) -> str` (sha256 of a canonical JSON).
- Produces: `near_match(a, b) -> bool`: same lab, date and patient; at least half the labels shared; and not identical.

- [ ] Tests:
  - `test_resent_report_is_suppressed_and_linked`: same spec rendered twice, different bytes. All open facts become `suppressed_duplicate`, their items close, `duplicate_of` is set, and it is audited.
  - `test_one_changed_value_is_an_amendment_not_a_duplicate`: `amends` is set. The changed values get `grouping_certain` fail with "changed from <old> in the report of <date>". Unchanged values route normally.
  - `test_group_step_is_idempotent`.
  - `test_duplicate_of_a_duplicate_points_at_the_original`.
- [ ] Implement, then commit.

### Task 4: "Same report?" across documents, and merging

**Files:** `careledger/pipeline/group.py`, `careledger/review.py` (`answer_grouping(engine, item_id, same: bool, user_id)`), `careledger/api/review_routes.py`, `careledger/api/models.py`; tests `tests/pipeline/test_group.py`, `tests/api/test_grouping_api.py`.

**Rule:** the question is raised when:
- a new report's header (lab, date, patient name) equals an earlier report's that is not a duplicate, from any channel, received within 72 h;
- the two share no analyte;
- at least one of them has a page with no header, or a page marked "Page x of y" with x > 1, as read by the generator's `page_of` field if present in read A; otherwise the header-only rule.

**On "same":** move the newer report's pages and facts into the earlier report, return decided facts to review (audited), and delete the empty report. **On "different":** close the question. Both re-route.

- [ ] Tests:
  - `test_second_photo_of_a_report_asks_same_report`.
  - `test_answer_same_merges_and_reroutes`.
  - `test_merge_returns_decided_facts_to_review`.
  - `test_answer_different_keeps_both`.
  - The API returns 409 on a stale item.
- [ ] Implement, then commit.

### Task 5: UI for grouping, duplicates and amendments

**Files:**
- `ui/src/review/GroupingPanel.tsx`: shows both reports' crops side by side, with keys Y and N.
- `ui/src/routes/review.tsx`.
- `ui/src/routes/inbox.tsx`: a "duplicate of …" / "amends …" note.
- Regenerated `schema.d.ts`.
- Tests `ui/src/routes/review.test.tsx`, `ui/src/routes/inbox.test.tsx`.

- [ ] Tests:
  - Y posts `{same: true}`.
  - Enter does nothing on a grouping item (an explicit answer is needed).
  - An amendment fact shows "changed from 6.1 in the report of 12/08/2026".
  - The Inbox shows duplicates greyed with a link to the original.
- [ ] Implement; typecheck; commit.

### Task 6: Generator cases, demo seed, end-to-end check

**Files:** `careledger/generator/` (`render_multi_pdf`, `amend(spec)`, `split_photos(spec)`, where split_photos renders a 2-page spec to two PNG documents), `careledger/devseed.py` (`--grouping-demo`), `tests/e2e/` (Playwright: a re-sent report is suppressed, the amendment shows its change), `docs/decisions/README.md` (063+), `README.md`, `docs/showcase-notes.md`.

- [ ] A small grouping check runs in `python -m careledger.eval --slices G`. It uses the ground-truth client, so no quota. On a fixed synthetic set it reports reports formed correctly, duplicates suppressed, amendments linked, patients auto-assigned and wrong patient assignments. Wrong assignments must be 0, and every miss must be a question, not a wrong answer.
- [ ] Full suites green; commit.
