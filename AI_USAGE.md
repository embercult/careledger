# AI Usage & Engineering Workflow (`AI_USAGE.md`)

CareLedger was built end to end using an AI-assisted, spec-driven, multi-agent workflow. This document maps every mandatory AI-development deliverable, explains the tools, models, and context-engineering patterns used, records concrete places where AI output had to be corrected, and documents how every artifact was verified programmatically.

---

## Mandatory AI Deliverables — Quick Index

| Deliverable | Location in This Repo | Highlights |
|---|---|---|
| **1. Instruction & context files** | [`AGENTS.md`](AGENTS.md), [`CLAUDE.md`](CLAUDE.md), [`GEMINI.md`](GEMINI.md), [`CONTEXT.md`](CONTEXT.md), [`.claudeignore`](.claudeignore) | Universal invariants (deadlock lock order, audit anchoring, source guard), 69-term canonical glossary, PowerShell 5.1 rules, and secret/raw-data context hygiene. |
| **2. Assistant config & extension folders** | [`.claude/`](.claude/) & [`.agents/`](.agents/) | Claude Code `settings.json` (1M context config), 3 active project memories (`.claude/memory/`), saved skill [`.claude/skills/ui-ux-pro-max/SKILL.md`](.claude/skills/ui-ux-pro-max/SKILL.md), plugin inventory (`.claude/skills-and-plugins.md`), and Antigravity global rules (`.agents/rules.md`). |
| **3. MCP server integrations** | [`.claude/mcp-integrations.md`](.claude/mcp-integrations.md), [`.agents/mcp-servers.json`](.agents/mcp-servers.json) | Claude Code Desktop built-in MCP (`update_plan` 119 calls, `wrap_up` 13 calls, `propose_branch`) + Antigravity `context7` (4 verified API/CI lookups), `chrome_devtools`, and `gitnexus`. |
| **4. Key-build prompt & session exports** | [`docs/ai-sessions/`](docs/ai-sessions/README.md) (`01`–`04`) | Verbatim excerpts covering architecture reviews, tricky bugs/eval catches, domain vocabulary refactor & 6-domain grills, final safety/fresh-clone fixes, and UI visual QA. |
| **5. AI usage & verification write-up** | [`AI_USAGE.md`](AI_USAGE.md) *(this file)* | Full tool/model split, human vs AI division, 5 context-engineering patterns, 8 concrete AI defects caught and fixed, and CI guardrails. |
| **6. Un-squashed commit history** | `git log main` (133+ real commits) | Full incremental history preserved without rebasing or squashing, with explicit `Co-Authored-By:` trailers across hardening, CI, UI polish, and documentation commits. |

### By the Numbers (Verified from Repository & CI)
- **133+** real, un-squashed commits across steps 0–10, hardening, CI, and UI polish
- **628** automated tests (**574** Python `pytest` + **54** React Vitest unit tests, including real Postgres 16 concurrency tests & **3** Playwright Chromium E2E flows)
- **78** append-only architectural decisions in [`docs/decisions/README.md`](docs/decisions/README.md) (with rejected alternatives and reversal triggers)
- **39** isolated subagent dispatches during the core build (research, pre-code adversarial architecture & decision reviews, per-step two-axis code reviews, blind EkaCare labeller)
- **11** Alembic migrations (`0001`–`0011`), **11** incremental step plans ([`docs/superpowers/plans/`](docs/superpowers/plans/)), and **6** domain grill transcripts ([`docs/grills/`](docs/grills/))

---

## 1. Tools, Models & Integrations

| Layer | Tool / Model | Role in CareLedger |
|---|---|---|
| **Primary build agent** | Claude Code Desktop (`claude-opus-5-5`, 1M context window) | Problem & competitor research, architecture spec (`docs/specs/`), 11 step plans (`docs/superpowers/plans/`), TDD implementation across steps 0–10, domain vocabulary refactor (`CONTEXT.md`), live evaluation harness, and 6-domain grilling (`docs/grills/`). |
| **Independent reviewer agent** | Claude Fable 5.2 (`claude-fable-5-2` via isolated `Agent` subagents; Opus fallback when Fable credits unavailable) | Fresh-context adversarial reviews with zero implementation bias: initial architecture review, decision-challenge review, per-step code reviews (steps 0–10), and whole-project two-axis review (standards + spec compliance). |
| **Hardening, CI & UI polish agent** | Antigravity (Google DeepMind — Gemini Helium / Gemini Neon) | Test-first fixes for all whole-project review findings & decision 077, fresh-clone Docker Compose + `demo load` verification, GitHub Actions CI, `ui-ux-pro-max` WCAG AA UI polish + Playwright visual QA, and submission documentation. |
| **Skills & workflow plugins** | `superpowers` (`brainstorming`, `writing-plans`, `executing-plans`, `test-driven-development`), `mattpocock-skills` (`domain-modeling`, `grilling`, `code-review`, `ask-matt`), `claude-api`, `ui-ux-pro-max` | Structured spec→plan→TDD discipline, domain glossary auditing, 6-domain grilling, two-axis code reviews, and clinical UI/UX accessibility polish. Full inventory: [`.claude/skills-and-plugins.md`](.claude/skills-and-plugins.md). |
| **MCP servers** | Claude Code Desktop built-in MCP (`ccd_turn`, `ccd_directory`); Antigravity `context7` (`resolve-library-id`, `query-docs`), `chrome_devtools`, `gitnexus` | Live plan tracking (`update_plan`), branch workflows, and live library/CI doc lookups (`context7` verified Pydantic v2 `datetime.date`, `astral-sh/setup-uv` v10, Recharts v3 `Tooltip`/`activeDot`, and React 19 accessible input labels). Configs: [`.claude/mcp-integrations.md`](.claude/mcp-integrations.md), [`.agents/mcp-servers.json`](.agents/mcp-servers.json). |
| **Runtime LLM inside CareLedger** | `gemini-3.5-flash-lite` (free tier; benchmarked against Gemma 4 31B, NVIDIA NIM, OpenRouter, Mistral) | Extracts structured lab values by citing OCR/PDF word IDs, checked by 14 deterministic gates. Completely separate from the development tools above. |

---

## 2. Development Workflow

```mermaid
flowchart LR
    H["Human: Lived Problem & Hard Constraints"] --> B["Brainstorm & Design Spec (rev 1 -> 8)"]
    B --> R1["2x Independent Fable Reviews (Arch + Decision Challenge)"]
    R1 --> S0["Step 0 Spike (OCR Bake-off, Grounding, Quota)"]
    S0 --> LOOP["Steps 1-10: Plan -> Failing Test -> Code -> Tests"]
    LOOP --> REV["Independent Two-Axis Review (Fresh Subagent)"]
    REV -->|Fix Findings| LOOP
    REV --> GRILL["6-Domain Grill + Canonical Glossary (CONTEXT.md)"]
    GRILL --> EVAL["Live Gemini Eval + 20-Fault Injection + Variance"]
    EVAL --> HARD["Safety Hardening + Fresh-Clone Docker Check"]
    HARD --> UI["UI/UX Polish (ui-ux-pro-max + Context7 + Visual QA)"]
```

---

## 3. Context-Engineering & Multi-Agent Patterns That Worked

Five concrete practices prevented typical AI coding failure modes across a multi-day, multi-tool build:

1. **Externalized, append-only memory over chat context:** Architectural invariants live in [`docs/specs/2026-12-17-careledger-design.md`](docs/specs/2026-12-17-careledger-design.md), [`CONTEXT.md`](CONTEXT.md), and 78 append-only entries in [`docs/decisions/README.md`](docs/decisions/README.md) — plus tool-level instruction files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`). Handing off from Claude Code (steps 0–10) to Antigravity (hardening, CI, UI polish) required zero re-explaining of lock order, audit anchoring, or domain vocabulary.
2. **Adversarial context separation (builder ≠ grader):** Every major phase ended with an isolated subagent reading *only* the spec and diff, explicitly instructed to hunt for safety violations (e.g., any path where an unverified, unhighlighted, or undated value could reach `doctor_brief()`). Almost every subtle bug in §5 below was uncovered by this separation.
3. **Turning prose rules into deterministic CI guardrails:** Prose rules in `CLAUDE.md`/`AGENTS.md` inevitably drift across long sessions; executable tests never do. When a step-9 rename left React components rendering unstyled classes, we added `test_every_class_the_ui_uses_is_styled()` to `tests/test_vocabulary.py`. When API changes risked frontend drift, `tests/api/test_openapi_contract.py` pinned OpenAPI JSON ↔ TypeScript `schema.d.ts`. When `demo/pack.jsonl` mixed models, `test_committed_demo_pack_has_one_model_and_schema` pinned single-model integrity.
4. **Live documentation lookup via MCP (`context7`) before codegen:** Instead of trusting stale training data, `.agents/rules.md` mandated `resolve-library-id` → `query-docs` before writing framework/CI code — catching current `astral-sh/setup-uv` v10 syntax, Pydantic v2 `datetime.date` JSON schema behavior, and Recharts v3 `Tooltip`/`activeDot` props on the first attempt.
5. **End-to-end reality checks beyond unit tests:** Unit tests pass against mocks while real deployments break. Running a literal `git clone` into an empty directory with `CARELEDGER_DEMO=1` and empty `GEMINI_API_KEY` caught the mixed-model demo-pack stall before submission; visually inspecting rendered Playwright screenshots caught UI loading/wrapping defects that all 54 Vitest and 3 E2E tests passed.

---

## 4. Human-Directed vs AI-Generated Breakdown

| Area | Human (Viplav) | AI Assistants |
|---|---|---|
| **Problem & constraints** | Chose the lived family lab-report problem; set hard constraints (free-tier APIs only, zero cost, Indian synthetic/public data only, zero real family medical records sent to free tiers, TypeScript UI, Windows native + Docker). | Researched Damco's governance focus, Indian PHR/lab competitors, LOINC/PyMuPDF licensing, and DPDP Act implications. |
| **Architecture & trade-offs** | Reviewed and approved design revisions (rev 1 → rev 8), ruled on stack pivots (Vite/React over Next.js, hand-built Postgres runner over DBOS, Flash-Lite over 3.8 Flash), requested multi-provider comparison (NIM, OpenRouter, Mistral), and approved grill recommendations. | Drafted `docs/specs/2026-12-17-careledger-design.md`, 78 append-only decision entries (`docs/decisions/README.md`), and 11 step plans. |
| **Code & UI implementation** | Directed scope, triggered independent code reviews, configured `.env` secrets/keys and Hugging Face dataset click-through, selected `ui-ux-pro-max` polish and live demo reset scope, verified live UI flows, and owned every merge/push decision. | Generated backend Python (`careledger/`), Alembic migrations (`0001`–`0011`), React/TypeScript UI (`ui/src/`), synthetic report generator, evaluation harness, CI workflow, and automated test suites via TDD. |
| **Verification & debugging** | Flagged the 8-hour stall, questioned stalled model providers, requested whole-project two-axis reviews, verified live WhatsApp/UI flows in browser, and directed final hardening + fresh-clone verification. | Executed 628 automated tests, Playwright browser runs, visual screenshot QA, 20-fault injection, live Gemini evals, blind AI labelling of EkaCare images (disclosed in decision 058), and fresh-clone Docker smoke tests. |

---

## 5. Where AI Helped Most vs Where AI Needed Correcting

| # | Defect / Blind Spot | How It Happened (AI Slip) | How It Was Caught & Fixed | Proof |
|---|---|---|---|---|
| 1 | **Eval would grade itself & row-shift grounding gap** | Initial design rev 3 lacked same-row geometry checks and independent eval grading. | Independent Claude Fable 5.2 architecture review caught 5 critical flaws before any code was written. | [`2026-12-17-architecture-review.md`](docs/reviews/2026-12-17-architecture-review.md) |
| 2 | **PyMuPDF AGPL licence conflict** | Initial stack chose PyMuPDF (`fitz`), which is AGPL-licensed and incompatible with an MIT repo. | Second Fable decision-challenge review flagged it; replaced with Apache-2.0 `pypdfium2` + `pdfplumber`. | [`2026-12-17-decision-challenge-review.md`](docs/reviews/2026-12-17-decision-challenge-review.md), Decision 034 |
| 3 | **8-hour silent hang on Gemini** | Step 0 spike client omitted HTTP timeouts; one hung call froze an overnight run for 8 hours. | Human flagged the 8-hour stall; added 180 s timeout + retries + live progress logging (and Fable caught that the first fix caught the wrong exception class). | Decision 040, `325420e`, [Excerpt 2](docs/ai-sessions/02-tricky-bugs-and-eval-breakthroughs.md) |
| 4 | **Single-angle tilt fix broke level rows** | On tilted phone photo `eka_002`, a single page-wide tilt angle fixed 6 steep rows but broke 2 level rows. | Measured on real photo pixels; replaced with leave-one-out neighbour-slope grounding bounded by half a row pitch (14/14 grounded, next-row citations still rejected). | Decisions 038 & 048 |
| 5 | **"20 of 20 faults caught" only tested 1 of 20** | Step 4 fault-injection harness let fault 1 revoke layout trust, so faults 2–20 ran on an untrusted layout and trivially went to review. | Independent step-4 reviewer caught it; fixing the harness exposed 4 text-layer escapes, which drove building the 14th gate (`pixels_agree`). | Decisions 062 & 073, [Excerpt 2](docs/ai-sessions/02-tricky-bugs-and-eval-breakthroughs.md) |
| 6 | **Two-column header matched referring doctor** | Grouping regex matched any line containing `"Name"`, putting `"Patient Name: Anita Rao · Ref. By: Dr. Ramesh Kumar"` under the doctor. | Independent step-5 reviewer caught it; tightened `patient_match` to require the exact patient field only. | Decision 063, [Excerpt 2](docs/ai-sessions/02-tricky-bugs-and-eval-breakthroughs.md) |
| 7 | **Mixed-model `demo/pack.jsonl` & safety review gaps** | Whole-project review found sticky re-route overwrite, ungrounded verification, undated values (077), and unanchored worker events; `RecordingClient` left 8 stale `gemini-3.8-flash` rows in `demo/pack.jsonl`. | Fixed all 5 safety gaps + decision 077 test-first; fresh-clone Docker check caught and fixed the mixed-model demo pack so `docker compose up --build` and `demo load` work with zero API keys. | Decisions 077 & 078, `f6b4bca`, [Excerpt 4](docs/ai-sessions/04-safety-review-fixes-and-fresh-clone-catch.md) |
| 8 | **Visual UI defects invisible to unit/E2E assertions** | After clinical UI polish, all 54 Vitest tests and 3 Playwright E2E tests passed, yet `docs/img/timeline.png` snapped `"Loading..."`, `Choose File` stayed unstyled, and ISO dates wrapped inside cards. | Reading the actual rendered Playwright PNGs caught all three; added `expect(page.locator(".lab-test").first).to_be_visible()`, styled `::file-selector-button`, and added `white-space: nowrap` on date/value cells. | `6b73d13`, [Excerpt 4 (Part C)](docs/ai-sessions/04-safety-review-fixes-and-fresh-clone-catch.md) |

---

## 6. How AI Output Was Verified (Programmatic Guardrails)

- **Domain vocabulary & CSS guard (`tests/test_vocabulary.py`):** Fails CI if any legacy term (`fact`, `analyte`, `auto-accept`, `read A/B`, `suppress*`, etc.) creeps back into Python, TypeScript, tests, or `README.md`, **and** verifies every `className` referenced in React `.tsx` files exists in CSS.
- **OpenAPI ↔ TypeScript contract (`tests/api/test_openapi_contract.py`):** Fails if `careledger/api/` changes without regenerating `ui/src/api/openapi.json` and `ui/src/api/schema.d.ts`, or if any route lacks a typed response schema.
- **Database concurrency & crash resilience (`tests/runner/`, `tests/pipeline/test_route.py`):** Real PostgreSQL 16 commits (`pgserver`) testing `SKIP LOCKED`, lease expiration, zombie-worker fencing, concurrent duplicate uploads (advisory locks), lock-ordering safety, and concurrent review `409` optimistic locking.
- **End-to-end browser & visual QA:** 54 Vitest + Testing Library unit tests, `tsc --noEmit`, `vite build`, 3 Playwright Chromium browser flows (`tests/e2e/test_review_flow.py`), and visual inspection of rendered screenshots (`docs/img/*.png`).
- **Quantitative evaluation (`eval/RESULTS.md`, `eval/MODELS.md`):** Live Gemini Flash-Lite evaluation across 3 slices (known layouts, held-out layouts, 31 real EkaCare Indian images), 20 planted faults (20/20 caught), and uncached variance check (0/115 changed).
- **Fresh-clone verification:** Clean `git clone` into an empty directory with `CARELEDGER_DEMO=1` and empty `GEMINI_API_KEY`: verified `docker compose up --build` (UI served, unauth refused, `basic_1.pdf` & `photo.png` replayed, `audit verify` `anchor_ok=True`) and native `python -m careledger.demo load` (10/10 files, `anchor_ok=True`).
- **Continuous Integration (`.github/workflows/ci.yml`):** Automated backend unit/contract/vocabulary/demo-pack checks (with Playwright Chromium installed for PDF generation tests) and frontend Vitest/typecheck/build on every push to `main`.

---

## 7. Commit History & Attribution

The full, un-squashed commit history (**133+** real incremental commits from step 0 through final hardening, CI, and UI polish) is preserved on `main` without rebasing or rewriting. Commits from the hardening phase onward carry explicit `Co-Authored-By:` trailers (earlier commits were created before co-author trailers were enabled in the local environment).
