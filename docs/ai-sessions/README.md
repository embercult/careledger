# Curated AI Session Exports (`docs/ai-sessions/`)

Verbatim prompt and session exports covering the **key engineering parts of the CareLedger build** (architecture decisions, tricky bugs, domain refactor, and final safety + fresh-clone verification), exported from Claude Code Desktop (`59a7c73a-9776-4106-8b5b-959b3c664539`) and Antigravity.

| File | Build Phase | What to look for |
|---|---|---|
| [`01-problem-framing-and-architecture-reviews.md`](01-problem-framing-and-architecture-reviews.md) | Problem selection & Design rev 1–6 | Scoping against Damco's governance focus, enforcing the free-tier / zero-private-data constraint, and two independent Claude Fable 5.2 reviews (catching self-grading eval, row-shift grounding, and PyMuPDF AGPL). |
| [`02-tricky-bugs-and-eval-breakthroughs.md`](02-tricky-bugs-and-eval-breakthroughs.md) | Spike, Eval & Grouping | The 8-hour no-timeout Gemini hang (040), real-photo tilt grounding on `eka_002` (038/048), garbled OCR unit `7p/6` (061), the independent review catching that "20 of 20 faults" only tested 1 of 20 (062 → `pixels_agree`), and the two-column referring-doctor header match (063). |
| [`03-vocabulary-refactor-and-domain-grills.md`](03-vocabulary-refactor-and-domain-grills.md) | Domain modeling & 6-domain grills | Locking down the 69-term `CONTEXT.md` glossary enforced programmatically by `tests/test_vocabulary.py`, plus structured `/grill-with-docs` across privacy, trust/routing, grouping, runtime, evaluation, and pitch. |
| [`04-safety-review-fixes-and-fresh-clone-catch.md`](04-safety-review-fixes-and-fresh-clone-catch.md) | Whole-project review, Fresh-clone check & UI Visual QA | Two-axis standards + spec review findings, test-first fixes (sticky re-route, highlighted-spot & collection-date guards, lock-order-safe revocation detail, worker audit anchoring), catching the mixed-model `demo/pack.jsonl` failure in Docker Compose, and `ui-ux-pro-max` + Context7 + Playwright visual QA polish. |

See [`AI_USAGE.md`](../../AI_USAGE.md) for the full narrative of tools, models, workflows, and verification methods.
