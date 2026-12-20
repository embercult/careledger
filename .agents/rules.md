# Antigravity User Rules (`.agents/rules.md`)

Global rules active during Phase 2 of the CareLedger build (whole-project review safety fixes, decision 077, fresh-clone Docker Compose verification, CI workflow, and submission prep):

1. **Always use Context7 for code generation, setup/configuration steps, and library/API documentation.** Automatically call the `context7` MCP tools (`resolve-library-id` → `query-docs`) to verify current APIs before writing framework or config code (used for Pydantic v2 `datetime.date` ISO validation in `VerifyBody` and `astral-sh/setup-uv` in GitHub Actions CI).
2. **Windows PowerShell 5.1 compatibility.** All shell commands must work in Windows PowerShell 5.1 (no bash `&&`/`||` chaining, no POSIX-only flags; use `;` with `$LASTEXITCODE` checks and PowerShell cmdlets).
