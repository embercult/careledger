# CareLedger — Antigravity / Gemini Instructions (`GEMINI.md`)

Read [`AGENTS.md`](AGENTS.md) and [`CONTEXT.md`](CONTEXT.md) first; they are the canonical source of truth for commands, invariants, and domain vocabulary.

## Antigravity / Gemini Working Rules
1. **Context7 MCP for library/API docs:** Always consult the `context7` MCP server (`resolve-library-id` → `query-docs`) before generating library, framework, CI, or configuration code (e.g., Pydantic v2 validation, FastAPI, SQLAlchemy Core, GitHub Actions `setup-uv`).
2. **Windows PowerShell 5.1 syntax only:** Never use bash-only chaining (`&&`, `||`) or POSIX flags (`rm -rf`, `head -n`). Use `;` with `$LASTEXITCODE` checks and PowerShell cmdlets (`Get-ChildItem`, `Remove-Item`, `Select-Object`).
3. **Never touch secrets or raw dataset images:** Never inspect or print `.env` values or commit anything under `data/raw/` or `var/`.
4. **Verification before sign-off:** Run targeted `pytest`, `tests/test_vocabulary.py`, `tests/api/test_openapi_contract.py`, UI `npm test` + `npm run typecheck` + `npm run build`, and fresh-clone Docker Compose (`CARELEDGER_DEMO=1`, no `GEMINI_API_KEY`) when touching pipeline, API, demo pack, or deployment paths.
5. **Configured rules & MCP servers:** Documented in [`.agents/`](.agents/).
