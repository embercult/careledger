# Claude Code Skills & Plugins Used

These skill bundles were active during the Claude Code Desktop build session (`59a7c73a-9776-4106-8b5b-959b3c664539`, 2026-12-16 to 2026-12-20).

## 1. `superpowers` Workflow Suite
| Skill | How it was used | Artifacts produced |
|---|---|---|
| `superpowers:brainstorming` | Explored the problem space, Damco fit, failure modes, and bounded-agency architecture before writing code | [`docs/specs/2026-12-17-careledger-design.md`](../docs/specs/2026-12-17-careledger-design.md) |
| `superpowers:writing-plans` | Broke the approved spec (rev 6–8) into 11 incremental, testable implementation plans | [`docs/superpowers/plans/`](../docs/superpowers/plans/) (steps 0–10) |
| `superpowers:executing-plans` | Executed each step on its own branch with per-task commits and independent review gates before fast-forward merging to `main` | 124 real commits across steps 0–10 |
| `superpowers:test-driven-development` | Enforced failing-test-first implementation for grounding, fencing, layout trust, grouping, erasure, and error taxonomy | `tests/` (557+ pytest tests) and `ui/src/**/*.test.tsx` (54 Vitest tests) |

## 2. `mattpocock-skills` Domain, Grilling & Code Review Suite
| Skill | How it was used | Artifacts produced |
|---|---|---|
| `mattpocock-skills:domain-modeling` | Audited inconsistent terminology across code, UI, and docs; established the 69-term canonical glossary and guard test | [`CONTEXT.md`](../CONTEXT.md), [`tests/test_vocabulary.py`](../tests/test_vocabulary.py) |
| `mattpocock-skills:grilling` (`/grill-with-docs`) | Stress-tested 6 core domains (privacy, trust/routing, grouping, runtime, evaluation, pitch) to uncover edge cases | [`docs/grills/`](../docs/grills/) (6 domain grill logs) → Step 10 plan |
| `mattpocock-skills:code-review` | Ran two-axis (standards + spec compliance) reviews on the OpenAI-compatible client branch and on the whole project | Decisions 076 & 078; 5 safety fixes & 3 UI/routing fixes |
| `mattpocock-skills:ask-matt` | Sanity-checked remaining scope before final real Gemini runs | Prioritised final eval + review fixes |

## 3. `claude-api` Skill
- Invoked once during initial model/vision pipeline research (before locking in Gemini free tier for runtime execution per decision 005).

## 4. `ui-ux-pro-max` Design Intelligence Skill
- Saved under [`.claude/skills/ui-ux-pro-max/SKILL.md`](skills/ui-ux-pro-max/SKILL.md).
- Applied during final frontend polish to audit and refine CareLedger's React + CSS UI against its 10-category priority checklist: WCAG AA contrast (`≥ 4.5:1`), `:focus-visible` keyboard focus rings, `44×44px` minimum interactive targets, `prefers-reduced-motion` support, semantic clinical design tokens, crisp inline SVG iconography (`aria-hidden="true"`), responsive overflow-safe data tables, and accessible chart/status hierarchy.
