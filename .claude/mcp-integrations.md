# Claude Code MCP Integrations & Multi-Agent Setup

## Built-in Claude Code Desktop MCP Tools Used
Observed directly from session `59a7c73a-9776-4106-8b5b-959b3c664539`:

- **`mcp__ccd_turn__update_plan`** (119 calls) — Maintained live multi-step execution checklists across research, spike, and implementation phases.
- **`mcp__ccd_turn__wrap_up`** (13 calls) — Milestone summaries at step completion boundaries.
- **`mcp__ccd_directory__propose_branch`** (1 call) — Branch creation/management integration.

## Multi-Agent Review Architecture (`Agent` tool — 39 subagent dispatches)
Rather than relying on a single conversation to self-review its own work, the build dispatched isolated subagents with fresh context:
- **Research subagents:** Researched Damco's domain focus, Indian PHR/lab-app competitors (Eka Care, ABHA, DRiefcase), OCR vs vision-LLM grounding benchmarks, LOINC licensing, and DPDP Act rules.
- **Independent architecture & decision reviewers (`claude-fable-5-2`):** Read only `docs/specs/2026-12-17-careledger-design.md` and challenged every choice without implementation bias ([`docs/reviews/2026-12-17-architecture-review.md`](../docs/reviews/2026-12-17-architecture-review.md), [`docs/reviews/2026-12-17-decision-challenge-review.md`](../docs/reviews/2026-12-17-decision-challenge-review.md)).
- **Per-step & whole-project two-axis reviewers:** Separate standards reviewer and spec-compliance reviewer dispatched after each step (steps 0–10) and across the entire repository.
- **Blind AI labeller (evaluation):** Labelled the 31 real EkaCare Indian lab images blind to CareLedger's pipeline output (decision 058), plus a second blind pass for printed collection dates.
