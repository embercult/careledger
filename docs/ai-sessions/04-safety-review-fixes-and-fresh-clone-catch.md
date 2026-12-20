# Session Excerpt 4: Whole-Project Two-Axis Code Review, Safety Fixes & Fresh-Clone Catch

**Tools:** Claude Code Desktop (`mattpocock-skills:code-review`, 2026-12-19) → Antigravity / Gemini Neon + Context7 MCP (2026-12-20)  
**What this shows:** Running an end-to-end standards + spec-compliance review across the entire repository, implementing all safety/correctness fixes test-first (including decision 077), and catching a showstopping mixed-model `demo/pack.jsonl` bug during the fresh-clone Docker Compose verification.

## Part A — Whole-Project Two-Axis Code Review (Claude Code, 2026-12-19)

---
## 🧑 User — 2026-12-19 07:06

<command-message>mattpocock-skills:code-review</command-message>
<command-name>/mattpocock-skills:code-review</command-name>

**🤖 Claude — 2026-12-19 07:07**

Both reviewers are reading the whole project now, one for standards and one against the design spec. The repo has no `docs/agents/issue-tracker.md`; if you want the skills to use an issue tracker, run `/setup-matt-pocock-skills`. The spec reviewer has been told to hunt hardest for any way a value could reach the doctor brief unverified, or an unapproved document could reach a model. The 08:10 UTC chain of real runs is still waiting in the background.

**🤖 Claude — 2026-12-19 07:10**

No response requested.

**🤖 Claude — 2026-12-19 07:14**

The whole-project review is done. The two axes are reported separately, as the skill requires. Nothing has been changed yet.

## Standards

**Breaks a written rule:**
1. **Source check in three places:** the "approved sources only" check is written three times. The demo replay copies it with the list hard-coded, and the routing gate checks a weaker version.
2. **UI copies server rules:** reject reasons exist in three places and dismiss reasons in two, instead of coming from the generated API types.
3. **Old words in code and UI:** words the glossary says to avoid that the guard test misses:
   - `READ_A_SCHEMA` and `READ_A_PROMPT` (the guard only checks lower case);
   - `rb_gate` and "table parser" for the table read;
   - `retry_prompt` for the re-ask;
   - `image_page` for a photo;
   - "Lab summary" and "Could not load the brief" on the doctor brief;
   - "not yet reviewed" and "checked by a family member" for verified.
4. **UI text outside `copy.ts`:** some text lives elsewhere, although that file says it's the one place for it. Some Inbox sentences are built on the server.
5. **Extract still assumes Gemini:** it imports the error types from the Gemini module, its client type says `GeminiClient`, and its docstring is out of date.
6. **Unlogged refusals:** a refused source check is never written to the call log.

**Code smells (judgement calls):**
- **Long functions:** `route_report` is about 160 lines, plus `handle_extract` and `answer_grouping`.
- **Import cycles:** `review` and the pipeline's grouping code import each other's private helpers, which needs a dozen imports inside functions.
- **Repeated status lists:** the open-status list is defined three times, and the hidden-status list is also written out inline.
- **Repeated normaliser:** the test-name normaliser is copied six times.
- **Matching message text:** the API finds quota waits by matching the wording of an error message.
- **Unused code:** `route.reroute` is never called.
- **Config read twice:** the worker reads `.env` itself instead of using the settings loader.

**Bugs found along the way:**
- **Silent review cards:** values sent to review by the pixel check, the unit check or "regrouped" show no "Why this needs your review", because the UI has no text for those reasons.
- **Older reports fail the date check:** the date check ignores the fallback page lookup, so a report without page links can never auto-check.
- **Wrong revocation message:** losing trust after a rejection says "after a correction".

## Spec

**Wrong, most severe first:**
1. **Confirmed by a test.** A value that was reopened, moved to another patient or report, or unhidden is auto-checked after a second re-route. The first re-route overwrites the reason that keeps it in review. Example: a caregiver moves a report to another patient, then picks the same patient again, or a worker requeue runs. The moved values are auto-checked without anyone looking. This breaks decision 075 and the design's "always review moved values".
2. **Verified with nothing highlighted:** a value whose cited words don't exist on the page can still be verified and reach the doctor brief. That breaks the core promise.
3. **Trust kept on any value:** "Duplicate row" keeps a layout's trust for any value, even one printed only once on the page.
4. **Erasure gaps:** values erasure sends back to review get no audit event each, and erased reports still count toward a layout's trust.
5. **Unanchored worker events:** audit events written by the worker (routing, grouping, give-ups) don't update the anchor file. Cutting them off the end of the log goes unnoticed until the next caregiver action.

**Missing:**
- **Test-code survival:** decision 043 says the evaluation measures whether test codes survive on photos. It doesn't.
- **Rate limiter:** there's no up-front rate limiter, only handling of rate-limit errors after the fact.

**README claims the code doesn't back:**
- **Stranger numbers:** it says strangers' numbers are kept; they're now hashed.
- **Pixel read:** it calls the pixel read "planned"; it's built.
- **Demo files:** it says "ten PDFs"; there are nine PDFs and one PNG.

**Worth a look:**
- **Seed script in the audit log:** the trusted-demo seed writes verifications under your caregiver name, and the screenshots may come from that data.
- **Non-Gemini providers:** decision 076 adds providers other than Gemini. That goes beyond the design's "Gemini free tier only", although you asked for it.
- **Stale range and flag:** a corrected value keeps the model's range and flag, so the brief can show a flag that doesn't fit the corrected number.

**Summary:** Standards has 6 rule breaks, 7 smells and 3 bugs; the worst is the triplicated source check. Spec has 5 wrong behaviours, 2 missing pieces and 3 stale README claims; the worst is moved or reopened values being auto-checked after a second re-route.

The fixes that matter most are spec 1–5, the three bugs, and the README claims. That's about an hour of test-first work, and the 08:10 UTC runs start in about 80 minutes. None of these paths affect the evaluation's simulated caregiver, so the numbers wouldn't change either way.

Should I fix the safety and correctness findings now, before the 08:10 runs, or after they finish?

---

## Part B — Implementing All Fixes & Fresh-Clone Docker Verification (Antigravity, 2026-12-20)

### Key Engineering Decisions & Debugging Highlights

1. **Sticky `regrouped` flag across re-routes (`careledger/route.py`):**
   - Root cause: `route_report()` checked `review_queue.reason IN ('regrouped', 'unlinked', 'reopened')` and then overwrote `review_queue.reason` to `'gates: regrouped'`, so a second `route_report()` silently auto-checked the reopened value.
   - Fix: persisted `always_review['regrouped']` as sticky inside `report_values.gates`, verified with 3 consecutive `route_report()` passes in `tests/pipeline/test_review_actions.py`.

2. **Highlighted-spot invariant & Decision 077 collection-date guard (`careledger/review.py`, `api/`, `ui/`):**
   - Consulted `context7` MCP (`/pydantic/pydantic`) to confirm Pydantic v2 `datetime.date` ISO validation for `VerifyBody.collection_date`.
   - Added `_has_highlight()` (valid 4-element `bbox` + existing cited word IDs in `schema.words`) and `_needs_collection_date()` (missing date OR ungrounded header date without a `report.collection_date_set` audit event). Enforced in both `review.verify()` and `review.doctor_brief()` (defense in depth), plus UI prompts/guards in `ValuePanel.tsx` and regenerated OpenAPI/TypeScript types (`openapi.json` → `schema.d.ts`).

3. **Lock-ordering catch during testing (`careledger/layouts.py` & `careledger/route.py`):**
   - The new test `test_revoked_layout_detail_distinguishes_rejection_from_correction` failed on first run because `layouts.revoke()` called `reroute_layout()` *before* appending the `layout.revoked` audit event (intentionally preserving the lock order: `report_values → layouts → audit_events`).
   - Fix: passed `revoke_reason` through `reroute_layout()` → `route_report()` instead of reordering the audit lock, keeping deadlock freedom intact while showing accurate `'after a rejection'` / `'after an erasure'` / `'after a correction'` detail.

4. **Showstopping fresh-clone Docker catch (`demo/pack.jsonl` & `careledger/demo/replay.py`):**
   - Running `docker compose up --build -d` on a fresh clone with `CARELEDGER_DEMO=1` and no `GEMINI_API_KEY` served the UI (`200`) and accepted uploads, but both documents stalled in `processing`.
   - Trace inspection (`/api/documents/{id}/trace`) exposed: `ValueError("the demo pack mixes models: ['gemini-3.5-flash-lite', 'gemini-3.8-flash']")`.
   - Root cause: `RecordingClient` filtered `self.recorded` in memory when resuming `.recording`, but appended new `gemini-3.5-flash-lite` rows onto 8 stale `gemini-3.8-flash` rows before atomic replace.
   - Fix: made `RecordingClient.__init__` strip stale model/schema entries from `.recording`, cleaned `demo/pack.jsonl` to the 12 clean `gemini-3.5-flash-lite` (`model_read/2`) rows, and added `test_committed_demo_pack_has_one_model_and_schema` + `test_record_drops_stale_rows_from_another_model`.
   - Re-ran fresh-clone check: Docker Compose replayed `basic_1.pdf` and `photo.png` with zero API key (`chain ok=True rows=44 anchor_ok=True`), and native `python -m careledger.demo load` loaded all 10 demo files (`chain ok=True rows=218 anchor_ok=True`).


---

## Part C — Clinical UI/UX Polish & Visual QA (`ui-ux-pro-max` + Context7 + Playwright, 2026-12-20)

### Pre-Edit Test & Invariant Audit (Preventing Regressions Before Writing Code)
Before editing any React component or stylesheet, every frontend test (`ui/src/**/*.test.tsx`), Playwright E2E test (`tests/e2e/test_review_flow.py`), and `tests/test_vocabulary.py` was inspected first. That pre-audit prevented four subtle regressions:
- `PageCrop.test.tsx` queries `container.querySelector("svg")!` — decorative SVG icons must never be placed inside `PageCrop`.
- `timeline.test.tsx` queries `document.querySelector(".lab-test svg")!` — decorative SVG icons must never be placed inside `.lab-test` cards ahead of Recharts' `<LineChart>`.
- `brief.test.tsx` asserts exact `cell[0].textContent` (`["HbA1c", "Urea"]`) and `trace.test.tsx` asserts exact `"fail"` cell text — visual status styling had to use CSS tints/borders rather than injecting extra text nodes.
- `tests/test_vocabulary.py::test_every_class_the_ui_uses_is_styled` fails CI if any `className="..."` literal in `.tsx` lacks a matching `.classname` rule in `.css`.

### Context7 Lookups & Visual Verification Catches (`6b73d13`)
- Queried `context7` MCP for **Recharts v3** (`LineChart` `Tooltip` `contentStyle`/`labelStyle` and `activeDot` props) and **React 19** accessible `<label>`/`<input>` patterns.
- Applied WCAG AA clinical teal/slate design tokens (`#0f6b6e` primary, 6.18:1 contrast on white), `:focus-visible` rings, `44px` minimum interactive targets, `prefers-reduced-motion`, decorative `aria-hidden="true"` inline SVGs (`ui/src/icons.tsx`), and overflow-safe responsive tables across all routes.
- **First-pass verification:** 54/54 Vitest tests, `tsc --noEmit`, `vite build`, `tests/test_vocabulary.py`, and 3/3 Playwright E2E flows passed immediately.
- **Visual QA catch:** Regenerating and reading the actual Playwright screenshots (`docs/img/*.png`) exposed three visual defects that unit and E2E assertions missed:
  1. `docs/img/timeline.png` captured `"Loading..."` before the timeline fetch resolved → added `expect(page.locator(".lab-test").first).to_be_visible()` in `tests/e2e/test_review_flow.py`.
  2. The native browser `Choose File` button inside Inbox's dropzone rendered unstyled → added `.drop input[type="file"]::file-selector-button` matching the clinical design system.
  3. 10-character ISO dates wrapped across two lines inside Timeline cards → added `white-space: nowrap` to date and value cells in `timeline.css`.
- Re-verified locally (54 Vitest, 8 vocabulary/OpenAPI/Playwright tests) and confirmed green GitHub Actions CI run `50631185013`.
