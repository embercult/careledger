# CareLedger Step 9 — One vocabulary, from the glossary to the database

> **Superseded in part during execution (user ruling: nothing is live):** old audit events were renamed too and the hash chain recomputed, so the Global Constraint "no audit row is touched" and Review Focus 3 (`test_trace_shows_old_and_new_audit_names`) no longer apply. See decision 070.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Code, database, API, UI, eval report, README and decision log all use the terms in `CONTEXT.md`. Nobody reading the repo, watching the video or querying the database meets two names for one thing.

**Architecture:** Migration 0008 renames tables, columns and enum values in place and rewrites the gate keys stored in each value's JSON. Python, TypeScript and docs follow in slices, and the full suite is green after each one. No behaviour changes: every test keeps its assertions and only its names change.

**Spec:** `CONTEXT.md` (31 terms), and the grilling session of 2026-12-18 (decisions Q1–Q29, all as recommended).

## The renames

| Area | Today | Becomes |
|---|---|---|
| Table | `facts` | `report_values` |
| Enum type | `fact_status` | `value_status` |
| Statuses | `auto_accepted`, `suppressed_duplicate`, `superseded` | `auto_checked`, `resent`, `replaced` |
| Columns on values | `read_a`, `read_b`, `analyte_key`, `supersedes` | `model_read`, `table_read`, `lab_test_key`, `replaces` |
| Table | `review_items`, column `fact_id` | `review_queue`, column `value_id` |
| Queue kinds | `fact`, `page` | `value`, `unreadable_page` |
| Table | `allowed_senders` | `family_phones` |
| Columns | `documents.sender`, `whatsapp_inbox.sender`, `whatsapp_outbox.to_phone` | `family_phone` in each |
| Gate keys in JSON | `read_b_agrees` | `table_read_agrees` |
| Python | `Fact…`, `fact`, `fact_id`, `analyte`, `Analyte`, `read_a`/`readb` modules, `reviewer` | `ReportValue…`, `value`, `value_id`, `lab_test`, `LabTest`, `model_read`/`table_read` modules, `caregiver` |
| Data file | `data/analytes.csv` | `data/lab_tests.csv` |
| Model-read schema id | `"read_a/1"` | `"model_read/1"` (the cache and demo pack start empty, so nothing is lost) |
| API | `/api/facts/{fact_id}/…`, `FactView`, `fact` fields | `/api/values/{value_id}/…`, `ValueView`, `value` fields |
| UI | `FactPanel`, `fact` props | `ValuePanel`, `value` props, copy per the glossary |
| New audit events | `fact.*`, `entity_ref fact:…`, `review_item:…` | `value.*`, `value:…`, `review_queue:…` |

**Kept on purpose:**
- `patient`, which is already the glossary term.
- Existing audit events: the log is append-only and hash-chained, so old rows keep their old action names. The trace view shows both, which records what was true when each event was written.
- Git history.

## Global Constraints

- No behaviour change: same gates, routing, statuses (renamed), API semantics and UI flows. A test's assertions change only where they quote a renamed name.
- Migration 0008 runs on a database holding real step-7 data and loses nothing. `downgrade()` restores 0007 exactly. `verify_chain` still passes after the upgrade (no audit row is touched).
- `value` is not used as a bare SQL identifier anywhere (`VALUES` is a keyword).
- `lab_test`, never `test`, in code: pytest collects `Test*` classes and `test_*` functions.
- Commits carry no Claude attribution. The branch is merged and pushed only after the final review.

## Review Focus

1. **The migration on live data:** stored gate JSON (`read_b_agrees`), enum values in existing rows, foreign keys and indexes after the table renames, and the `review_kind` values. Pinned by `test_migration_0008_keeps_step7_data`.
2. **A name missed in a string:** SQL in `text()` calls, JSON keys, audit action names, API paths in the UI, and `eval/facts.csv` column names. Pinned by `test_no_old_names_left` (a grep test with an explicit allow-list: migrations ≤ 0007, the audit-history reader, and `CONTEXT.md` _Avoid_ lines).
3. **Old audit events still readable:** the trace view renders both `fact.verified` and `value.verified`. Pinned by `test_trace_shows_old_and_new_audit_names`.
4. **Cached model answers:** the schema-id change means a cache miss, never a wrong hit. Pinned by `test_model_read_schema_id_is_in_the_cache_key`.

---

### Task 1: Migration 0008 and the schema

**Files:** `migrations/versions/0008_vocabulary.py`, `careledger/schema.py`, `tests/test_migration_0008.py`.

- [ ] Write `test_migration_0008_keeps_step7_data`. It migrates a fresh database to 0007 and inserts one of each:
  - document from WhatsApp, with an allowed phone, an inbox row and an outbox row;
  - report;
  - value with status `auto_accepted`, gate JSON holding `read_b_agrees`, and `read_a`, `analyte_key`, `supersedes` set;
  - review item of kinds `fact` and `page`;
  - audit event.

  It then upgrades to head and asserts every renamed table, column, enum value and JSON key, that row counts are unchanged, and that `verify_chain` is ok. Then it downgrades to 0007 and asserts the old shape.
- [ ] RED, then implement 0008 and `schema.py`.

  The enum uses `ALTER TYPE … RENAME VALUE`. The gate JSON is rewritten with `jsonb` operators in one `UPDATE`.

  The JSON rewrite has to get past the audit trigger without touching it: only `report_values` rows change, not `audit_events`.
- [ ] GREEN, `tests/test_schema.py` green. Commit.

### Task 2: Python — pipeline, routing, review, data

**Files:**
- `careledger/{schema,route,review,normalise,validate,layouts,trace,devseed}.py`;
- `careledger/pipeline/*`, `careledger/llm/read_a.py` → `model_read.py`, `careledger/readb.py` → `table_read.py`;
- `careledger/data/*`, `data/analytes.csv` → `data/lab_tests.csv`;
- `careledger/generator/*`, `careledger/whatsapp/*`, `careledger/demo/*`, `careledger/runner/*`;
- their tests.

- [ ] Rename in code and tests together. `git mv` keeps file history.
- [ ] New audit action names (`value.*`). Write `test_trace_shows_old_and_new_audit_names` first (RED), then make it pass.
- [ ] Write `test_model_read_schema_id_is_in_the_cache_key` first, then change the schema id.
- [ ] Full backend suite green. Commit.

### Task 3: Eval

**Files:** `careledger/eval/*`, `tests/eval/*`.
- `reviewer` → `caregiver`.
- Report wording per the glossary: "Auto-checked values", "Model read / table read agreement", "Values shown".
- `eval/facts.csv` → `eval/values.csv`, with its column names updated.

The committed `eval/RESULTS.md` is left until the next real run regenerates it.

- [ ] Suite green. Commit.

### Task 4: API and UI

**Files:**
- `careledger/api/{models,review_routes,app}.py`;
- `ui/src/**`, with `FactPanel.tsx` → `ValuePanel.tsx`;
- the regenerated `openapi.json` and `schema.d.ts`;
- `tests/api/*`, `tests/e2e/*`.

- [ ] Rename the paths, models, props and copy per the glossary ("Why this needs your review" lists review reasons).
- [ ] Backend, UI (vitest + tsc) and e2e green. Commit.

### Task 5: The guard against relapse, and the README

- [ ] `test_no_old_names_left`: no `fact`, `analyte`, `read_a`, `read_b`, `auto_accepted`, `suppressed_duplicate`, `superseded`, `review_items`, `allowed_senders` or `reviewer` in `careledger/`, `ui/src/`, `tests/` or `README.md`, apart from the allow-list. It is RED until the last stragglers go.
- [ ] `README.md` and `docs/showcase-notes.md` use the glossary. `CONTEXT.md`'s "(the code's name)" notes are removed now that they are false. Commit.

### Task 6: The decision log

- [ ] Reword decisions 001–069 in the glossary's terms, keeping numbers, dates and substance. Add a line at the top: wording updated to `CONTEXT.md` on 2026-12-18; the original wording is in Git history.
- [ ] Add **070 One vocabulary**: why a glossary, why the rename went down to the database, and what was kept (`patient`, the audit history). Commit.

### Task 7: Verify, review, merge

- [ ] Full suite, UI, e2e, `docker compose build`, then `up` and one upload through the containers.
- [ ] An independent review of the branch on the most capable model; fix Critical and Important findings test-first.
- [ ] Merge to `main` and push to `origin`.
