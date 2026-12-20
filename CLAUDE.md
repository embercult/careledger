# CareLedger — Claude Code Instructions (`CLAUDE.md`)

Read [`AGENTS.md`](AGENTS.md) and [`CONTEXT.md`](CONTEXT.md) first; they are the canonical source of truth for commands, invariants, and domain vocabulary.

## Claude Code Working Conventions
- **Plan-then-TDD workflow:** Use structured specs (`docs/specs/`), step plans (`docs/superpowers/plans/`), and test-driven development (`superpowers:test-driven-development`). Write failing tests before implementation edits.
- **Decision tracking:** Record every significant technical choice (context, options, decision, why, trade-off, what would change my mind) in [`docs/decisions/README.md`](docs/decisions/README.md) in the same turn. Supersede/amend entries; never delete them.
- **Independent reviews:** After each milestone, dispatch an independent reviewer subagent (clean context, no implementation bias) checking both code standards and spec compliance against `docs/specs/2026-12-17-careledger-design.md` and `CONTEXT.md`.
- **Project constraints:** Free-tier models only (`gemini-3.5-flash-lite` default; zero paid APIs), Indian data only (synthetic or privacy-checked EkaCare dataset; zero real family medical reports), Windows 11 with PowerShell 5.1 (`$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\careledger"`).
- **Project memory & skills:** Active project memory files and skill/MCP inventories are tracked in [`.claude/`](.claude/).
