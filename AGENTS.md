# CareLedger — Agent Instructions (`AGENTS.md`)

Universal engineering rules for AI coding agents working in this repository (Claude Code, Antigravity, Cursor, Codex, etc.).

## Core Promise
**"Every value in the doctor brief traces back to a highlighted spot on the original report and a caregiver's verification."**
Never weaken a gate, bypass the source guard, or allow ungrounded/undated values into `doctor_brief()`.

## Domain Vocabulary (Enforced by Test)
- [`CONTEXT.md`](CONTEXT.md) defines the 69-term canonical glossary (`Value`, `Report`, `Caregiver`, `Auto-checked`, `Verified`, `Model read`, `Table read`, `Re-ask`, `Approved source`, `Quota wait`, etc.).
- Legacy terms are rejected programmatically by `tests/test_vocabulary.py` across `careledger/`, `tests/`, `ui/src/`, and `README.md`. That test also verifies every CSS class used in React components exists in CSS.

## Exact Commands (Windows PowerShell 5.1)
PaddleOCR/RapidOCR wheels hit Windows' 260-char path limit inside deep folders; keep the venv short:

```powershell
$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\careledger"

# Fast unit + vocabulary + OpenAPI contract checks
uv run pytest -q tests/test_vocabulary.py tests/api/test_openapi_contract.py

# Fast suite (skips slow OCR/Playwright e2e; ~11 min due to pixel_read OCR)
uv run pytest -q -m "not slow"

# After ANY change to careledger/api/models.py or routes (test fails if skipped)
uv run python -m careledger.api.openapi_export
Push-Location ui; npm run gen:api; npm test; npm run typecheck; npm run build; Pop-Location

# Local Postgres & zero-key demo replay
uv run python -m careledger.devdb start
$env:CARELEDGER_DEMO = "1"; uv run python -m careledger.demo load
uv run python -m careledger.audit verify
```

## Architecture & Concurrency Invariants
- **Pipeline:** `pages → words → extract (model read, grounding, 1 re-ask, pixel read) → route (group + 14 gates)`.
- **Locking order (deadlock prevention):** Always lock `report_values` (ordered by `id`) → `reports` → `layouts` → `audit_events` advisory lock (`pg_advisory_xact_lock`). Never call `audit.append()` before `route_report()`/`reroute_layout()` in the same transaction.
- **Audit anchoring:** Every committed state change that appends to `audit_events` (API review actions, intake, erasure, worker steps) must sync `audit_anchor` after commit via `write_anchor()`.
- **Approved sources only:** Never send unapproved documents or real family health reports to any LLM provider. Only signed synthetic reports, privacy-checked EkaCare images in `data/eka_manifest.json`, and SHA-256-matched `demo/files/` may pass `SourceGuard`.

## Anti-Patterns (Do Not Do)
- **Never run two `pytest` processes concurrently** — they share `%USERPROFILE%\.careledger-pgtest`.
- **Never hand-edit `eval/RESULTS.md` or `eval/MODELS.md`** — regenerate via `python -m careledger.eval`; incomplete runs go to `*.partial.*`.
- **Never print `.env` or secret values** in logs, tests, commits, or chat output.
- **Never silently fall back between LLM providers/models** (decision 040).
- **Never delete decision log entries** — append or amend in [`docs/decisions/README.md`](docs/decisions/README.md).

## Definition of Done
1. Failing test written first; regression tests cover the fix or feature.
2. `tests/test_vocabulary.py` and `tests/api/test_openapi_contract.py` pass (OpenAPI JSON + `ui/src/api/schema.d.ts` synced if API changed).
3. UI `npm test`, `npm run typecheck`, and `npm run build` pass if `ui/` changed.
4. Architectural/trade-off changes recorded in [`docs/decisions/README.md`](docs/decisions/README.md).
5. Un-squashed, descriptive commit(s) with AI `Co-Authored-By:` trailer when AI-assisted.
