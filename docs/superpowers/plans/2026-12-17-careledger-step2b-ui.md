# CareLedger Step 2b — Review UI, Timeline and Doctor Brief Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A caregiver logs in, uploads a report, watches it move through the pipeline, reviews each value one at a time against a highlighted crop of the original page (keyboard first), picks the parent, and sees a timeline and a printable doctor brief that contains only human-verified values.

**Architecture:** A Vite + React + TypeScript single-page app in `ui/` (decision 034). TanStack Router for typed routes, TanStack Query for server state. API types are generated from FastAPI's OpenAPI schema with `openapi-typescript` and used through `openapi-fetch`, so a backend change that breaks the UI fails the type check; a pytest pins the committed schema to the app's live one. In development Vite proxies `/api` to FastAPI; for end-to-end tests and the demo, FastAPI serves the built `ui/dist`. A `devseed` command fills a database with reviewed-ready synthetic reports through the real pipeline, with a ground-truth stand-in for Gemini (no network).

**Tech Stack:** Node 24, Vite, React 19, TypeScript (strict), @tanstack/react-router, @tanstack/react-query, openapi-fetch + openapi-typescript, Recharts, Vitest + Testing Library + jsdom; Playwright (Python, already installed) for one end-to-end test; FastAPI/Pydantic response models on the backend.

**Spec:** `docs/specs/2026-12-17-careledger-design.md` (rev 7) — §1 core promise, §2 goals 3, 5, anti-goal "showing an unverified number as human-approved", §5.1 UI line, §6 fact lifecycle (timeline vs brief), §10 step 2 ("review UI → timeline; stub patient picker; minimal doctor brief"). Decisions 010, 034, 041, 047, 049. Step 2a API: `careledger/api/app.py`, `careledger/api/review_routes.py`.

**Scope note:** Screens in 2b: Login, Inbox (upload + documents with status), Review, Timeline, Doctor brief. The Document trace screen is step 3 (it shows gates that do not exist yet). No styling framework: plain CSS with custom properties, in one stylesheet per screen.

## Global Constraints
- Everything from steps 1–2a still holds (uv env path, MIT, no Claude attribution, no Gemini in tests).
- **The UI must never present a value as human-approved unless its status is `verified`.** Timeline points that are not verified are visibly labelled "auto-checked, not yet reviewed" (none exist in step 2, but the label is built and tested). The brief shows only verified values and says so.
- Every value shown in Review sits next to its source crop with the cited words highlighted (core promise).
- TypeScript `strict: true`; no `any` in `ui/src` except generated files; `npm run typecheck`, `npm test` and `npm run build` must pass.
- API types come only from `ui/src/api/schema.d.ts`, generated from `ui/src/api/openapi.json`, which a pytest keeps equal to `create_app().openapi()`.
- Keyboard: every review action reachable without a mouse; shortcuts shown on screen.
- Node dependencies: MIT/BSD/Apache/ISC only, recorded in `docs/spikes/licences.md`.

## Review Focus
1. **Someone else verified the fact first (409):** the screen says so, reloads the item, and never shows the stale value as saved. Pinned by Task 4's `review shows conflict and reloads`.
2. **A crop box near the page edge or a tall/wide page:** the highlight lands on the cited words at any displayed size. Pinned by Task 4's `overlay scales boxes to the displayed image`.
3. **An auto-checked (not verified) value in the timeline:** labelled as not reviewed and drawn differently; never in the brief. Pinned by Task 5's `timeline labels unreviewed points` and Task 6's `brief lists only verified values`.
4. **Session expires mid-review (401):** the app returns to login and comes back to the same screen after login. Pinned by Task 2's `401 redirects to login and back`.
5. **Upload rejected by the source guard or too large:** the reason is shown in plain words and the file list is unchanged. Pinned by Task 3's `rejected upload shows the reason`.

---

### Task 1: Typed API contract and static serving

**Files:**
- Create: `careledger/api/models.py`, `careledger/api/openapi_export.py`, `tests/api/test_openapi_contract.py`
- Modify: `careledger/api/app.py`, `careledger/api/review_routes.py` (add `response_model=` to every route), `pyproject.toml` (nothing new)

**Interfaces:**
- Produces Pydantic models in `models.py`: `User`, `Me`, `UploadResult(document_id, status, duplicate_of, reason)`, `DocumentRow`, `RowWord(id, text, box)`, `FactView` (fields of `review.fact_view`), `ReviewItem(item_id, kind, reason, report_id, fact: FactView | None, page: PageRef | None)`, `PageRef(page_id, page_image_url)`, `VerifyResult`, `RejectResult`, `DismissResult`, `Patient`, `AssignResult`, `TimelinePoint`, `BriefValue`, `BriefAnalyte`, `Brief`. `GET /api/review/next` returns `ReviewItem | None`.
- `python -m careledger.api.openapi_export ui/src/api/openapi.json` writes `create_app(settings).openapi()` with sorted keys (settings built from fixed test values; no DB access needed to build the schema).
- `create_app` mounts `ui/dist` at `/` with an SPA fallback to `index.html` for non-`/api` paths **only if** `ui/dist/index.html` exists.

- [ ] **Step 1: Failing tests:** `test_every_route_has_a_response_schema` (every path/method in `app.openapi()` except logout has a `200`/`201` response with a `$ref` or typed schema, not `{}`); `test_committed_schema_matches_app` (the committed `ui/src/api/openapi.json` equals the export; the failure message says to run the export); `test_spa_fallback_serves_index` (tmp `ui/dist` with an `index.html` → `GET /review` returns it; `GET /api/nope` stays 404).
- [ ] **Step 2–4:** run (FAIL) → implement (models, route annotations, export module, static mount; generate and commit `ui/src/api/openapi.json`) → run (PASS, whole suite green).
- [ ] **Step 5: Commit** `git commit -m "Type every API response and export the OpenAPI schema for the UI"`

### Task 2: UI scaffold, typed client, login and app shell

**Files:**
- Create: `ui/package.json`, `ui/tsconfig.json`, `ui/vite.config.ts`, `ui/index.html`, `ui/src/main.tsx`, `ui/src/router.tsx`, `ui/src/api/client.ts`, `ui/src/api/schema.d.ts` (generated), `ui/src/auth.tsx`, `ui/src/routes/login.tsx`, `ui/src/routes/shell.tsx`, `ui/src/styles/base.css`, `ui/src/test/setup.ts`, `ui/src/test/server.ts` (a tiny fetch mock keyed by method + path), `ui/src/routes/login.test.tsx`, `ui/src/auth.test.tsx`

**Interfaces:**
- `npm run gen:api` = `openapi-typescript src/api/openapi.json -o src/api/schema.d.ts`; `npm run typecheck` = `tsc --noEmit`; `npm test` = `vitest run`; `npm run build` = `tsc --noEmit && vite build`; `npm run dev` proxies `/api` → `http://127.0.0.1:8000`.
- `api` = `createClient<paths>({ baseUrl: "" , credentials: "include" })` with a middleware that, on 401, stores the current location and navigates to `/login?next=<path>`.
- Routes: `/login`, and inside the shell (requires `GET /api/me`): `/` (Inbox), `/review`, `/patients/$patientId/timeline`, `/patients/$patientId/brief`. Shell shows the user name, logout, nav, and a "values here are synthetic or public test data" banner.

- [ ] **Step 1: Failing tests:** `login.test.tsx` — `logs in and goes to next` (POST /api/login 200 → navigates to `?next`), `shows wrong password` (401 → "Wrong name or password"); `auth.test.tsx` — `401 redirects to login and back` (a 401 from any API call → `/login?next=/review`).
- [ ] **Step 2–4:** scaffold, `npm install`, generate types, implement → `npm test`, `npm run typecheck` PASS.
- [ ] **Step 5:** record Node dependency licences (`npx license-checker --summary` or package metadata) in `docs/spikes/licences.md`; **Commit** `git commit -m "Scaffold the React UI with a typed API client, login and app shell"`

### Task 3: Inbox — upload and pipeline status

**Files:** `ui/src/routes/inbox.tsx`, `ui/src/routes/inbox.css`, `ui/src/routes/inbox.test.tsx`, `ui/src/copy.ts` (plain-language text for every reject reason and status)

**Interfaces:** file input + drop zone (PDF/PNG/JPEG); `POST /api/documents` as multipart; documents list (`GET /api/documents`) polled every 3 s while any document is `received`/`processing`; each row shows status in words, source, and for rejections the reason from `copy.ts` (`qr_unreadable` → "This photo has no readable CareLedger test code, so it was not accepted." etc.); a "Review now" link when there are open review items.

- [ ] **Step 1: Failing tests:** `uploads and lists the document`, `rejected upload shows the reason` (422 `pii_not_checked` → the copy text; list unchanged except the rejected row), `too large is refused` (400 `too_large`), `polls while processing and stops when done`.
- [ ] **Step 2–4:** implement → tests, typecheck PASS.
- [ ] **Step 5: Commit** `git commit -m "Add the Inbox: upload with plain-language rejections and live pipeline status"`

### Task 4: Review screen

**Files:** `ui/src/routes/review.tsx`, `ui/src/review/PageCrop.tsx`, `ui/src/review/FactPanel.tsx`, `ui/src/review/PatientPicker.tsx`, `ui/src/review/PageItem.tsx`, `ui/src/review/useShortcuts.ts`, `ui/src/routes/review.css`, `ui/src/review/*.test.tsx`

**Interfaces:**
- `PageCrop({imageUrl, pageWidth, pageHeight, bbox, words, citedIds})` — the page image scaled to the panel width, an SVG overlay in page-pixel `viewBox` (so boxes scale with the image), the fact's bbox outlined, cited words filled; the view scrolls to centre the bbox; a "show whole page" toggle.
- `FactPanel` shows label (from cited words), value, unit, range, flag; badges for `ungrounded` (with reason codes in words) and `unit_matches_evidence: fail` ("the model read the unit as X; the page text says Y"); actions: **Enter** verify, **E** edit value/unit then Enter to save as a correction, **R** reject (choose a reason: "not a test result", "duplicate row", "unreadable", "other" → sent as text), **S** skip to next.
- `PatientPicker` for `kind="patient"` items (two seeded parents, keys **1**/**2**); `PageItem` for `kind="page"` items (shows the page, dismiss reasons from the API's four codes).
- After each action: invalidate `review/next`, show a 2 s confirmation ("Verified · Haemoglobin 12.4 g/dL"), focus stays on the panel. A 409 shows "Someone else changed this value — reloaded" and refetches. Empty queue → "Nothing to review" with links to timelines.
- `pageWidth/pageHeight` come from a new field on `FactView` and `PageRef`: `page_width_px`, `page_height_px` (backend change in this task, with a pytest).

- [ ] **Step 1: Failing tests:** `overlay scales boxes to the displayed image` (bbox 1000 px wide on a 2000 px page rendered 500 px wide → SVG rect width in rendered pixels 250; uses `viewBox`); `enter verifies and loads the next item`; `edit then enter saves a correction` (POST body has `value`); `reject requires a reason`; `review shows conflict and reloads` (409 → message, `review/next` refetched); `ungrounded badge explains the reason`; `patient item assigns with key 1`; `page item can be dismissed`; backend `test_fact_view_has_page_size`.
- [ ] **Step 2–4:** implement → tests, typecheck PASS.
- [ ] **Step 5: Commit** `git commit -m "Add the keyboard-first review screen with the highlighted source crop"`

### Task 5: Timeline

**Files:** `ui/src/routes/timeline.tsx`, `ui/src/routes/timeline.css`, `ui/src/routes/timeline.test.tsx`

**Interfaces:** `GET /api/patients/{id}/timeline` grouped by label; one small Recharts line per analyte with ≥ 2 dated points, a table for every analyte; verified points solid, auto-checked points hollow with the legend "auto-checked, not yet reviewed"; patient switcher; link to the brief.

- [ ] **Step 1: Failing tests:** `groups points by analyte`, `timeline labels unreviewed points` (a `human_verified: false` point renders the label text and a hollow marker class), `empty timeline explains why` ("No reviewed values yet").
- [ ] **Step 2–4:** implement → PASS.
- [ ] **Step 5: Commit** `git commit -m "Add the per-parent timeline that marks unreviewed values"`

### Task 6: Doctor brief (print)

**Files:** `ui/src/routes/brief.tsx`, `ui/src/routes/brief.css` (with `@media print`), `ui/src/routes/brief.test.tsx`

**Interfaces:** `GET /api/patients/{id}/brief`; header with parent name, date generated, "Only values checked by a family member against the original report are listed."; one table row per analyte with latest value, unit, date and up to 3 earlier values; each value footnoted with "report <short id>, page N, checked by <name>"; Print button (`window.print()`); print CSS hides navigation.

- [ ] **Step 1: Failing tests:** `brief lists only verified values` (renders exactly the API's analytes and the explanatory sentence), `each value cites page and reviewer`, `print button calls window.print`.
- [ ] **Step 2–4:** implement → PASS.
- [ ] **Step 5: Commit** `git commit -m "Add the printable doctor brief of human-verified values"`

### Task 7: Demo seed and one end-to-end browser test

**Files:** `careledger/devseed.py`, `tests/e2e/test_review_flow.py`, `README.md` (UI section)

**Interfaces:**
- `python -m careledger.devseed --n 3` — generates n synthetic reports, ingests them, runs `pages`, `words` and `extract` with a `GroundTruthGemini` client that answers from each report's ground truth (no network), leaving facts to review. Refuses to run against a database URL that is not `devdb`/localhost.
- E2E (pytest, marked `e2e`, Playwright Chromium, headless): builds the UI (`npm run build`, skipped if Node is missing), starts uvicorn on a free port against the test database with `ui/dist` served, seeds 1 report via devseed functions, logs in, reviews every fact with Enter, assigns the parent with key 1, opens the timeline and the brief, asserts the brief has one row per analyte and the audit chain verifies.

- [ ] **Step 1: Failing test** as above.
- [ ] **Step 2–4:** implement → PASS (also `npm test`, `npm run typecheck`, `npm run build`, full pytest).
- [ ] **Step 5:** screenshots of Review, Timeline and Brief from the E2E run into `docs/img/` (synthetic data only) for the showcase notes; decisions 052 (UI test strategy: component tests + one E2E), 053 (FastAPI serves the built UI); **Commit** `git commit -m "Add a demo seed and an end-to-end browser test of the review flow"`
