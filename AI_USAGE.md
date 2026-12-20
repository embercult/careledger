# AI Usage & Engineering Workflow (`AI_USAGE.md`)

CareLedger was built end to end using an AI-assisted, spec-driven, multi-agent workflow. This document records the tools and models used, the division of responsibility between human and AI, concrete places where AI helped or had to be corrected, and how every output was verified.

---

## 1. Tools, Models & Integrations

| Layer | Tool / Model | Role in CareLedger |
|---|---|---|
| **Primary build agent** | Claude Code Desktop (`claude-opus-5-5`, 1M context window) | Problem & competitor research, architecture spec (`docs/specs/`), 11 step plans (`docs/superpowers/plans/`), TDD implementation across steps 0–10, domain vocabulary refactor (`CONTEXT.md`), live evaluation harness, and 6-domain grilling (`docs/grills/`). |
| **Independent reviewer agent** | Claude Fable 5.2 (`claude-fable-5-2` via isolated `Agent` subagents; Opus fallback when Fable credits unavailable) | Fresh-context adversarial reviews with zero implementation bias: initial architecture review, decision-challenge review, per-step code reviews (steps 0–10), and whole-project two-axis review (standards + spec compliance). |
| **Final hardening & verification agent** | Antigravity (Google DeepMind — Gemini Helium / Gemini Neon) | Test-first fixes for all whole-project review findings & decision 077, fresh-clone Docker Compose + `demo load` verification, CI workflow, and AI submission documentation. |
| **Skills & workflow plugins** | `superpowers` (`brainstorming`, `writing-plans`, `executing-plans`, `test-driven-development`), `mattpocock-skills` (`domain-modeling`, `grilling`, `code-review`, `ask-matt`), `claude-api`, `ui-ux-pro-max` | Structured spec→plan→TDD discipline, domain glossary auditing, 6-domain grilling, two-axis code reviews, and UI/UX accessibility & visual polish. Full inventory: [`.claude/skills-and-plugins.md`](.claude/skills-and-plugins.md). |
| **MCP servers** | Claude Code Desktop built-in MCP (`ccd_turn`, `ccd_directory`); Antigravity `context7` (`resolve-library-id`, `query-docs`), `chrome_devtools`, `gitnexus` | Live plan tracking (`update_plan`), branch workflows, and up-to-date library/CI doc lookups (`context7` used for Pydantic v2 `datetime.date` validation and `astral-sh/setup-uv` v10 GitHub Actions). Configs: [`.claude/mcp-integrations.md`](.claude/mcp-integrations.md), [`.agents/mcp-servers.json`](.agents/mcp-servers.json). |
| **Runtime LLM inside CareLedger** | `gemini-3.5-flash-lite` (free tier; benchmarked against Gemma 4 31B, NVIDIA NIM, OpenRouter, Mistral) | Extracts structured lab values by citing OCR/PDF word IDs, checked by 14 deterministic gates. Completely separate from the development tools above. |

---

## 2. Development Workflow

```mermaid
flowchart LR
    H["Human: Problem, Constraints & Lived Context"] --> B["Brainstorm & Design Spec (rev 1 -> 8)"]
    B --> R1["2x Independent Fable Reviews (Arch + Decision Challenge)"]
    R1 --> S0["Step 0 Spike (OCR bake-off, Grounding, Quota)"]
    S0 --> LOOP["Steps 1-10: Plan -> Failing Test -> Code -> Tests"]
    LOOP --> REV["Independent Two-Axis Review (Fresh Subagent)"]
    REV -->|Fix Findings| LOOP
    REV --> GRILL["6-Domain Grill + Domain Glossary (CONTEXT.md)"]
    GRILL --> EVAL["Live Gemini Eval + 20-Fault Injection + Variance"]
    EVAL --> HARD["Final Safety Fixes + Fresh-Clone Docker Check"]
```

### Instruction, Memory & Guardrail Files Included in This Repo
- **Instruction files:** [`AGENTS.md`](AGENTS.md), [`CLAUDE.md`](CLAUDE.md), [`GEMINI.md`](GEMINI.md), and the 69-term canonical glossary [`CONTEXT.md`](CONTEXT.md).
- **Security/context hygiene:** [`.claudeignore`](.claudeignore) keeps `.env`, raw dataset images (`data/raw/`), and local runtime state (`var/`) out of agent context.
- **Assistant config folders:** [`.claude/`](.claude/) (`settings.json`, 3 active project memory files in `.claude/memory/`, `skills/ui-ux-pro-max/SKILL.md`, `skills-and-plugins.md`, `mcp-integrations.md`) and [`.agents/`](.agents/) (`rules.md`, `mcp-servers.json`).
- **Key-build session exports:** [`docs/ai-sessions/`](docs/ai-sessions/README.md) (4 verbatim engineering excerpts covering architecture reviews, tricky bugs/eval catches, vocabulary refactor/grills, and final safety + fresh-clone fixes).

---

## 3. Human-Directed vs AI-Generated Breakdown

| Area | Human (Viplav) | AI Assistants |
|---|---|---|
| **Problem & constraints** | Selected the lived family lab-report problem; set hard constraints (free-tier APIs only, "buy nothing", Indian synthetic/public data only, zero real family health data sent to free tiers, TypeScript UI, Windows native + Docker). | Researched Damco's governance focus, Indian PHR/lab competitors, LOINC/PyMuPDF licensing, and DPDP Act implications. |
| **Architecture & trade-offs** | Reviewed and approved design revisions (rev 1 → rev 8), ruled on stack pivots (Vite/React over Next.js, hand-built Postgres runner over DBOS, Flash-Lite over 3.8 Flash), requested multi-provider comparison (NIM, OpenRouter, Mistral), and approved grill recommendations. | Drafted `docs/specs/2026-12-17-careledger-design.md`, 78 append-only decision entries (`docs/decisions/README.md`), and 11 step plans. |
| **Code & UI implementation** | Directed scope, triggered code reviews, configured `.env` secrets/keys and Hugging Face dataset click-through, verified live UI flows, and owned every merge/push decision. | Generated backend Python (`careledger/`), Alembic migrations (`0001`–`0011`), React/TypeScript UI (`ui/src/`), synthetic report generator, evaluation harness, and automated test suites via TDD. |
| **Verification & debugging** | Caught the 8-hour stall, questioned provider stalls, requested whole-project reviews, and directed final hardening + fresh-clone verification. | Executed test suites, Playwright browser runs, fault injection, live Gemini evals, blind AI labelling of EkaCare images (disclosed in decision 058), and fresh-clone Docker smoke tests. |

---

## 4. Where AI Helped Most vs Where AI Needed Correcting

The highest leverage came from **adversarial separation**: never letting the same agent context build and grade its own work, and encoding repeated corrections into deterministic tests.

| # | Defect / Blind Spot | How It Happened (AI Slip) | How It Was Caught & Fixed | Proof |
|---|---|---|---|---|
| 1 | **Eval would grade itself & row-shift grounding gap** | Initial design rev 3 lacked same-row geometry checks and independent eval grading. | Independent Claude Fable 5.2 architecture review caught 5 critical flaws before any code was written. | [`2026-12-17-architecture-review.md`](docs/reviews/2026-12-17-architecture-review.md) |
| 2 | **PyMuPDF AGPL licence conflict** | Initial stack chose PyMuPDF (`fitz`), which is AGPL-licensed and incompatible with an MIT repo. | Second Fable decision-challenge review flagged it; replaced with Apache-2.0 `pypdfium2` + `pdfplumber`. | [`2026-12-17-decision-challenge-review.md`](docs/reviews/2026-12-17-decision-challenge-review.md), Decision 034 |
| 3 | **8-hour silent hang on Gemini** | Step 0 spike client omitted HTTP timeouts; one hung call froze an overnight run for 8 hours. | User flagged the 8-hour stall; added 180 s timeout + retries + live progress logging (and Fable caught that the first fix caught the wrong exception class). | Decision 040, `325420e`, [Excerpt 2](docs/ai-sessions/02-tricky-bugs-and-eval-breakthroughs.md) |
| 4 | **Single-angle tilt fix broke level rows** | On tilted phone photo `eka_002`, a single page-wide tilt angle fixed 6 steep rows but broke 2 level rows. | Measured on real photo pixels; replaced with leave-one-out neighbour-slope grounding bounded by half a row pitch (14/14 grounded, next-row citations still rejected). | Decisions 038 & 048 |
| 5 | **"20 of 20 faults caught" only tested 1 of 20** | Step 4 fault-injection harness let fault 1 revoke layout trust, so faults 2–20 ran on an untrusted layout and trivially went to review. | Independent step-4 reviewer caught it; fixing the harness exposed 4 text-layer escapes, which drove building the 14th gate (`pixels_agree`). | Decisions 062 & 073, [Excerpt 2](docs/ai-sessions/02-tricky-bugs-and-eval-breakthroughs.md) |
| 6 | **Two-column header matched referring doctor** | Grouping regex matched any line containing `"Name"`, putting `"Patient Name: Anita Rao · Ref. By: Dr. Ramesh Kumar"` under the doctor. | Independent step-5 reviewer caught it; tightened `patient_match` to require the exact patient field only. | Decision 063, [Excerpt 2](docs/ai-sessions/02-tricky-bugs-and-eval-breakthroughs.md) |
| 7 | **Mixed-model `demo/pack.jsonl` & safety gaps** | Whole-project review found sticky re-route overwrite, ungrounded verification, undated values (077), and unanchored worker events; `RecordingClient` left 8 stale `gemini-3.8-flash` rows in `demo/pack.jsonl`. | Fixed all 5 safety gaps + decision 077 with regression tests; fresh-clone Docker check caught and fixed the mixed-model demo pack so `docker compose up --build` and `demo load` work with zero API keys. | Decisions 077 & 078, `f6b4bca`, [Excerpt 4](docs/ai-sessions/04-safety-review-fixes-and-fresh-clone-catch.md) |

---

## 5. How AI Output Was Verified (Programmatic Guardrails)

Prose instructions in `CLAUDE.md`/`AGENTS.md` drift across long sessions; every critical convention is pinned by automated checks:

- **Domain vocabulary & CSS guard (`tests/test_vocabulary.py`):** Fails CI if any legacy term (`fact`, `analyte`, `auto-accept`, `read A/B`, `suppress*`, etc.) creeps back into Python, TypeScript, tests, or `README.md`, AND verifies every `className` referenced in React `.tsx` files is defined in CSS.
- **OpenAPI ↔ TypeScript contract (`tests/api/test_openapi_contract.py`):** Fails if `careledger/api/` changes without regenerating `ui/src/api/openapi.json` and `ui/src/api/schema.d.ts`, or if any route lacks a typed response schema.
- **Database concurrency & crash resilience (`tests/runner/`, `tests/pipeline/test_route.py`):** Real PostgreSQL 16 commits (`pgserver`) testing `SKIP LOCKED`, lease expiration, zombie-worker fencing, concurrent duplicate uploads (advisory locks), and concurrent review `409` optimistic locking.
- **End-to-end browser & UI tests:** 54 Vitest + Testing Library unit tests, `tsc --noEmit`, `vite build`, and Playwright browser tests (`tests/e2e/test_review_flow.py`).
- **Quantitative evaluation (`eval/RESULTS.md`, `eval/MODELS.md`):** Live Gemini Flash-Lite evaluation across 3 slices (known layouts, held-out layouts, 31 real EkaCare Indian images), 20 planted faults (20/20 caught), and uncached variance check (0/115 changed).
- **Fresh-clone verification:** Clean `git clone` into an empty directory with `CARELEDGER_DEMO=1` and empty `GEMINI_API_KEY`: verified `docker compose up --build` (UI served, unauth refused, `basic_1.pdf` & `photo.png` replayed, `audit verify` `anchor_ok=True`) and native `python -m careledger.demo load` (10/10 files, `anchor_ok=True`).
- **Continuous Integration (`.github/workflows/ci.yml`):** Automated backend unit/contract/vocabulary checks and frontend test/typecheck/build on every push.

---

## 6. Commit History

The full, un-squashed commit history (124+ real incremental commits from step 0 through final hardening) is preserved on `main` without rebasing or rewriting. Commits from the final hardening phase onward include explicit `Co-Authored-By:` trailers (earlier commits were made without co-author trailers enabled in the local environment).
