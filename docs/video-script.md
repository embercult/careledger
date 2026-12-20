# CareLedger — Complete Video Script (12–15 minutes)

**Track:** Build at Damco — Engineer Track  
**Required sections & timings:**
- **Part 1 — Problem Framing (2–3 min):** 0:00 – 2:30
- **Part 2 — System Design (5–6 min):** 2:30 – 7:50
- **Part 3 — Tradeoffs (3–4 min):** 7:50 – 11:15
- **Part 4 — Failure Modes (2 min):** 11:15 – 13:20

**Numbers source:** Verified directly from [`eval/RESULTS.md`](../eval/RESULTS.md), [`eval/MODELS.md`](../eval/MODELS.md), [`README.md`](../README.md), and [`docs/decisions/README.md`](decisions/README.md).  
**Pacing:** ~1,900 spoken words ≈ **13 minutes** spoken at ~145 WPM, landing around **13.5 – 14.5 minutes** with live commands and tab switches.

---

## Pre-recording setup checklist

Run these once before hitting Record so every demo runs locally with **no Gemini API key**:

```powershell
# 1. Start local Postgres 16 (or run Docker Compose with CARELEDGER_DEMO=1)
$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\careledger"
uv run python -m careledger.devdb start

# 2. Load the recorded demo set (replays Gemini's real answers from demo/pack.jsonl)
$env:CARELEDGER_DEMO = "1"
uv run python -m careledger.demo load

# 3. Register Mum's simulated WhatsApp number
uv run python -m careledger.whatsapp phones add +919800000001 Mum

# 4. In two separate terminals, start API + worker (demo mode + matching WhatsApp secret)
$env:CARELEDGER_DEMO = "1"; $env:WHATSAPP_APP_SECRET = "demo-whatsapp-secret"; $env:WHATSAPP_VERIFY_TOKEN = "demo-verify-token"
uv run python -m careledger.api
# Second terminal:
$env:CARELEDGER_DEMO = "1"; $env:GEMINI_API_KEY = ""; $env:WHATSAPP_APP_SECRET = "demo-whatsapp-secret"
uv run python -m careledger.runner.worker
```

*(For an uncluttered recording, the live local DB is pre-seeded with just the 4 baseline reports `basic_1`–`basic_4`: `basic_1`–`basic_3` verified so the layout is trusted (`clean=3`), `basic_4` holding 5 `auto_checked` values + 3 verified abnormal values, and an empty Review queue so `photo.png` appears #1 immediately when sent via WhatsApp.)*

**Browser tabs to have open (logged in as `Viplav`, hard-refresh `Ctrl+Shift+R` for the updated clinical UI):**
1. **Tab 1:** CareLedger Inbox (`http://127.0.0.1:8000`) — keep `var/unapproved_photo.png` ready to drop into the upload zone for the 0:50 refusal beat.
2. **Tab 2:** Three demo lab reports side by side (`demo/files/basic_1.pdf`, `demo/files/resent.pdf`, and tilted `demo/files/photo.png`).
3. **Tab 3:** `README.md` showing the Mermaid architecture diagram and green CI badge.
4. **Tab 4:** `basic_4`'s Trace page (`http://127.0.0.1:8000/documents/<basic_4_id>/trace`) showing all 14 gates passing in green.
5. **Tab 5:** `docs/decisions/README.md`, `eval/RESULTS.md`, `eval/MODELS.md`, `AI_USAGE.md`, and `.claude/`.
6. **Tab 6:** GitHub repo (`https://github.com/embercult/careledger`) + green GitHub Actions CI run.

> **Note on the opening story:** Written around taking your mom (55, South Delhi) to a doctor for heavy breathing without her old records. Adjust any small detail (lab area or specific test) before recording so it matches your exact memory in the 20-minute Q&A.

---

## Beat Sheet (At a Glance)

| Section | Time | Beat | On screen |
|---|---|---|---|
| **1. Problem Framing (2–3 min)** | 0:00 – 0:50 | Lived hook | Camera / phone gallery of forwarded reports |
| | 0:50 – 1:25 | Privacy rule at intake | Inbox refusing an unapproved photo (source guard) |
| | 1:25 – 2:30 | Why it's hard & market gap | Two lab layouts + tilted photo side by side |
| **2. System Design (5–6 min)** | 2:30 – 3:05 | Core promise & stack | `README.md` Mermaid architecture diagram |
| | 3:05 – 4:15 | Durable runner, pipeline & audit log | Architecture diagram / pipeline steps |
| | 4:15 – 6:00 | Live walkthrough: 1 value end to end | `whatsapp.simulator` (`photo.png`) → Inbox → Review crop → `Enter` → Doctor brief |
| | 6:00 – 7:50 | Bounded agency, 14 gates & grouping | Timeline (`basic_4.pdf`) → Trace view (14 gates) → Grouping |
| **3. Tradeoffs (3–4 min)** | 7:50 – 10:00 | Six core architecture trade-offs | `docs/decisions/README.md` (039/076, 004/036, 007/073, 015, 010/017, 025/026) |
| | 10:00 – 11:15 | Evaluation numbers & AI workflow | `eval/RESULTS.md`, `eval/MODELS.md`, `AI_USAGE.md` |
| **4. Failure Modes (2 min)** | 11:15 – 12:25 | Three live failure demos | `demo misaligned`, `demo resent`, `demo kill-worker` (+ `demo quota`) |
| | 12:25 – 13:20 | Bugs caught, honest limits & close | `docs/reviews/`, `RESULTS.md` limitations, GitHub repo URL |

---

## Part 1 — Problem Framing (2–3 min | 0:00 – 2:30)

### 0:00 – 0:50 | The Lived Problem

**[ON SCREEN]** You on camera (or a phone gallery of forwarded reports).

**SAY:**
> A few months ago, my mom — she's 55, we live in South Delhi — started having heavy breathing just climbing the stairs at home. We went to a doctor, and after checking her chest, his first question was: *"Do you have her last few blood reports? I want to see her haemoglobin and thyroid trend over the past year."*
>
> She'd done those tests — a CBC from home collection, a thyroid panel near Saket, an older printout in a plastic folder at home. We'd left in a hurry without the folder. I sat in the clinic scrolling through months of WhatsApp forwards and Gmail PDFs, squinting at blurry photos, unsure which report was March and which was October. The doctor couldn't compare a single trend — he just re-ordered the baseline tests.
>
> That's **CareLedger**: the reports exist, they're just scattered, and when it counts, nobody can trust the history.

---

### 0:50 – 1:25 | Governance at the Door (The Privacy Rule)

**[ON SCREEN]** CareLedger **Inbox** (`http://127.0.0.1:8000`). Drop `var/unapproved_photo.png` into the upload dropzone and point to the red refusal banner and `Not accepted` pill: *"This file has no readable CareLedger test code, so it was not accepted..."*

**SAY:**
> One deliberate rule up front: I'm **not** uploading my mom's real reports here.
>
> This build uses a free-tier vision model whose provider may read what we send. So a **source guard** enforces it at intake: only watermarked synthetic reports with a signed test code on every page, privacy-checked EkaCare dataset images, or the ten committed demo files matched by SHA-256 bytes get through. Everything else is refused at the door; only its fingerprint and refusal reason are kept.

---

### 1:25 – 2:30 | Why It's Hard & Market Gap

**[ON SCREEN]** Show `demo/files/basic_1.pdf`, `demo/files/resent.pdf`, and tilted `demo/files/photo.png` side by side.

**SAY:**
> Why isn't this a weekend LLM wrapper? Five things break naive extraction on Indian lab reports.
>
> First, formats are chaotic: clean digital PDFs, tilted WhatsApp photos, two reports in one PDF, or one report split across two photos. Second, one test prints five ways — *Haemoglobin*, *Hb*, *HGB* — across different units, S.I. copies, and older cumulative columns. Third, families re-forward the same report in different files, and labs send amended reports changing one number. Fourth, both parents get tested the same day at the same lab — mixing them up is a silent clinical error. Fifth, vision models shift rows and read the neighbour's number.
>
> Existing tools like Eka Care, ABHA apps, and lab portals either lock you into one chain or run opaque extraction with no row-level proof. In medical history, a confident silent error is worse than nothing.

---

## Part 2 — System Design (5–6 min | 2:30 – 7:50)

### 2:30 – 3:05 | Core Promise & High-Level Architecture

**[ON SCREEN]** Show the Mermaid architecture diagram in [`README.md`](../README.md).

**SAY:**
> Everything in CareLedger enforces one core promise:
>
> **"Every value in the doctor brief traces back to a highlighted spot on the original report and a caregiver's verification."**
>
> The stack is FastAPI, PostgreSQL 16, a React TypeScript UI whose API types are generated directly from OpenAPI — pinned by a contract test — a content-addressed file store, a hash-chained audit log, and Docker Compose running Postgres, migrations, API, and worker.

---

### 3:05 – 4:15 | Durable Runner, 4-Step Pipeline & Audit Chain

**[ON SCREEN]** Keep the architecture diagram visible (optionally glance at `careledger/runner/queue.py`).

**SAY:**
> Documents arrive via web upload or a signed WhatsApp webhook. Once the **source guard** approves a file, intake stores it by SHA-256 hash, uses a Postgres advisory lock so simultaneous duplicate uploads never double-process, mints a random 32-byte **document key**, and enqueues step one.
>
> Execution runs on a hand-built Postgres job queue using `SELECT ... FOR UPDATE SKIP LOCKED`, fenced lease tokens, heartbeats, and `run_after` backoff/quota waits. Four idempotent steps process every document:
> 1. `pages` renders each page to PNG and hashes its pixels.
> 2. `words` reads the PDF text layer on digital PDFs, or RapidOCR on photos and image-backed scans.
> 3. `extract` calls `gemini-3.5-flash-lite` to cite **exact OCR word IDs**, verifies same-row geometry with leave-one-out tilt slopes, allows at most **one bounded re-ask** naming failed rows, and on digital PDFs runs a **pixel read** OCR pass under each value.
> 4. `route` splits multi-report PDFs, resolves patients, links resents and amendments, and evaluates **14 deterministic gates**.
>
> Every state change appends to a trigger-protected, hash-chained **audit log** storing only HMAC fingerprints under the document key — never plaintext values — and syncs an external `audit_anchor` file after every API or worker commit.

---

### 4:15 – 6:00 | Live Walkthrough: One Value End to End

**[ON SCREEN]**
1. Terminal — run:
   ```powershell
   $env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\careledger"
   $env:WHATSAPP_APP_SECRET = "demo-whatsapp-secret"
   uv run python -m careledger.whatsapp.simulator send demo/files/photo.png --from 919800000001
   ```
2. **Inbox** → new top row from `WhatsApp · Mum`, green `Ready to review` pill; click `Review extracted values →`.
3. **Review** → tilted `photo.png` appears #1 with teal-highlighted crop on the left and the sticky value card on the right (*"values from photos are always checked by a person"*). Press `Enter` (`Matches the page`).
4. **Doctor brief** → click Sushila Devi → `Doctor brief →`: printable clinical summary listing verified values only, red abnormal flag pills, provenance citations (`report <id>, page <n>, checked by Viplav`), and amber *"Newer values not yet checked by a person"* links where `basic_4` has auto-checked values.

**SAY:**
> Let's follow one value end to end. I'll send `demo/files/photo.png` — tilted three degrees and slightly blurred like a phone snap — through the WhatsApp simulator. The webhook verifies Meta's `X-Hub-Signature-256` over the raw body, enforces a 1-megabyte cap, drops strangers keeping only a hashed phone number, and deduplicates retries by message ID. In Inbox it shows up as **WhatsApp · Mum** with a green **Ready to review** status.
>
> Clicking straight into **Review**, `photo.png` is right at the front of the queue: the extracted value sits beside the teal-highlighted crop on the original page, styled for calm clinical readability with WCAG AA contrast, 44-pixel targets, and full keyboard navigation. Photos **never** auto-check — a person always looks.
>
> Review has four built-in safety guards: keyboard-first controls (`Enter` verifies, `E` edits, `R` rejects with a code, `S` skips) with a **300-millisecond settle guard** against rapid-tapping; optimistic `version` locking returning `409` if two caregivers collide; complete refusal to verify any value with **no highlighted spot**; and a once-per-report **collection date prompt** whenever a report's date is missing or ungrounded (decision 077).
>
> I'll press `Enter` to verify. Over in the **Doctor brief**, we get a clean printable clinical handover of **verified values only** — never auto-checked, never undated, never unhighlighted — each citing document, page number, and caregiver, while clearly flagging whenever newer auto-checked values still await a person.

---

### 6:00 – 7:50 | Bounded Agency, the 14 Gates & Grouping

**[ON SCREEN]**
1. **Timeline** (`Sushila Devi`) → point to the legend pill: solid teal dots (`checked by a family member`) vs hollow amber dots and shaded rows (`auto-checked, not yet reviewed`) from `basic_4.pdf`.
2. **Document Trace** (`/documents/<basic_4_id>/trace`) → pipeline steps, model calls, and the **14-gate matrix** showing green `pass` cells (`grounded`, `table_read_agrees`, `pixels_agree`, `dates_valid`, `layout_trusted`, `text_layer_page`) for the 5 auto-checked values and `abnormal` review reasons for the 3 flagged values.

**SAY:**
> Where does automation actually save time? **Bounded agency**: the model proposes with at most **one re-ask**; deterministic code decides trustworthiness; a human decides truth.
>
> On clean digital PDFs, CareLedger fingerprints each lab's layout from its lab name, header words, and column positions. Once a caregiver verifies **three clean reports** — five-plus values, zero corrections, zero rejected real rows — that layout earns trust. On report four, normal values passing **all 14 gates** become **auto-checked** on the Timeline, clearly labelled, and still kept out of the Doctor brief.
>
> Here in **Trace** you can audit every step attempt, model call, and all 14 gates. Three carry the heaviest safety load:
> - `table_read_agrees`: an independent geometric table parser with zero LLM calls must match test, number, unit, range, and flag.
> - `pixels_agree`: OCR directly over the rendered pixels under each value catches even a corrupted PDF text layer.
> - `dates_valid`: the collection date itself must be plausible and grounded to printed words on the page.
>
> Abnormal values, photos, qualitative results, low-confidence OCR, and reopened/regrouped values always stop for a person — with a sticky `regrouped` flag surviving repeated re-routes. One correction or unique-row rejection immediately revokes trust and returns open auto-checked values to review.
>
> Finally, `group` splits multi-report PDFs by header, auto-assigns a patient **only** on an exact unique name inside the patient field (never referring doctors), and asks *"Same report?"* side by side for split files.

---

## Part 3 — Tradeoffs (3–4 min | 7:50 – 11:15)

### 7:50 – 10:00 | Six Key Decisions, Alternatives & Reversal Triggers

**[ON SCREEN]** Scroll through [`docs/decisions/README.md`](decisions/README.md) (039/076, 004/036, 007/073, 015, 010/017, 025/026).

**SAY:**
> Every major choice lives append-only in our 78-entry decision log with alternatives and what would change my mind. Six define the design:
>
> 1. **Gemini 3.5 Flash-Lite by measurement (039, 076):** I added an OpenAI-compatible client and ran 24 pages across five free vision models — Flash-Lite, Gemma 4 31B, two NVIDIA NIM models, OpenRouter Gemma, and Mistral. Only Flash-Lite completed (`eval/MODELS.md`: 95% F1, 0 silent errors, 4.9 s/call); the rest hit 503s, safety-screening outages, rate limits, or refused keys. *Change my mind:* a reliable zero-retention model beating Flash-Lite on F1, silent errors, and uptime.
> 2. **OCR word IDs over LLM coordinates + RapidOCR over PaddleOCR (004, 036):** Vision-LLM boxes drift; word IDs turn provenance into exact classification. RapidOCR ran 8–24 s per image versus PaddleOCR's 6–11 minutes on CPU. *Change my mind:* an LLM matching OCR's word-level box accuracy.
> 3. **Three independent reads — Model + Table + Pixel (007, 073):** Two LLMs fail in correlated ways and burn double quota; geometric parsing and pixel OCR are orthogonal. *Trade-off:* unseen layouts auto-check 0%, staying safe at the cost of review clicks.
> 4. **Hand-built Postgres runner over DBOS/Temporal (015):** ~200 lines of `SKIP LOCKED` and fenced leases with zero lock-in. *Change my mind:* multi-service or week-long workflows.
> 5. **Photos never auto-check & human-only Doctor brief (010, 017):** Accepts higher photo review load for zero silent photo errors. *Change my mind:* large-scale real Indian photo benchmarks proving near-zero error.
> 6. **Per-document HMAC crypto-erasure & Source Guard (025, 026):** Erasing a document destroys its key and updates layout trust without breaking hash-chain verification. *Change my mind for production:* zero-retention contract, consent, KMS encryption at rest, and remote audit anchoring before real family data.

---

### 10:00 – 11:15 | Evaluation Numbers & AI-Assisted Workflow

**[ON SCREEN]** Show [`eval/RESULTS.md`](../eval/RESULTS.md) and [`AI_USAGE.md`](../AI_USAGE.md).

**SAY:**
> Measured on live `gemini-3.5-flash-lite` — and what the numbers do and don't prove:
> - **Silent errors (wrong auto-checked values):** On **24 known-layout synthetic reports**, **39%** (111 values / 18 reports) auto-checked with **0 silent errors** — 95% upper bound is still **≤ 17% of reports**, stated plainly. On **12 new-layout reports** (3 post-freeze layouts) and **31 real EkaCare images**, **0% auto-checked** safely.
> - **Model read alone:** F1 **100%** known, **86%** new, **93%** real images (90% precision, 97% recall — extras were mostly real S.I. or cumulative rows rejected in review).
> - **Variance, grouping & faults:** Uncached variance across 10 pages was **0 of 115 values**. Grouping handled **25 of 25** edge cases and **40 of 40** header patients (**0 wrong**). Fault injection planted 20 faults on a trusted layout: **20 caught, 0 escaped**.
>
> Quick note on my AI workflow (documented in `AI_USAGE.md`, `AGENTS.md`, `.claude/`, `.agents/`, and `docs/ai-sessions/`): I used adversarial multi-agent separation (spec → TDD → fresh-context independent reviewers), reusable workflow and UI skills (`superpowers`, `mattpocock-skills`, and `ui-ux-pro-max` under `.claude/skills/`), Context7 MCP for live library/CI doc lookups, and deterministic CI guardrails — `test_vocabulary.py` pins our 69-term glossary and verifies every CSS class used in React is styled, `test_openapi_contract.py` pins Python-to-TypeScript types, and 54 Vitest tests plus Playwright browser E2E tests back every UI change.

---

## Part 4 — Failure Modes (2 min | 11:15 – 13:20)

### 11:15 – 12:25 | Three Live Failure Demos

**[ON SCREEN — 11:15]** Run `uv run python -m careledger.demo misaligned`.

**SAY:**
> Three live failure demos on the real pipeline and database.
>
> First, `demo misaligned`: the model pulls row two's number for row one's test. Row-geometry grounding catches `not_same_row`, logs **one** bounded re-ask, and holds the value in review with its crop.

**[ON SCREEN — 11:38]** Run `uv run python -m careledger.demo resent`.

**SAY:**
> Second, `demo resent`: the same report arrives in two different files and layouts, bypassing file hashing. Exact lab, date, patient, and `(test, value)` multiset matching links the second as a **resent report** (`already_shown`). Change one number and it becomes an **amendment** flagging *"changed from X"*; when unsure, it asks *"Same report?"*.

**[ON SCREEN — 12:00]** Run `uv run python -m careledger.demo kill-worker`. Point to killed PID, attempt 2, and `rejected (fenced)`.

**SAY:**
> Third, `demo kill-worker`: a real worker claims `words` on a 5-second lease and gets killed mid-step. After the lease expires, worker 2 resumes as attempt 2 and finishes. When the dead worker's old lease token tries to commit, Postgres rejects it — **fenced out** against zombie overwrites. For free-tier 429s, `demo quota` reschedules via `run_after` as a **quota wait** without burning an attempt.

---

### 12:25 – 13:20 | Bugs Caught, Honest Limits & Close

**[ON SCREEN]** Briefly show [`docs/reviews/`](reviews/) and GitHub repo (`https://github.com/embercult/careledger`).

**SAY:**
> Independent reviews, evals, and fresh-clone testing caught real defects I had missed: a self-grading eval; an 8-hour timeout hang; a fault harness that revoked trust on fault 1 and only tested **1 of 20** (fixing it exposed 4 text-layer escapes and led to `pixels_agree`); a two-column header matching a referring doctor; 43 undated verified values on real images (decision 077); sticky re-route and worker-anchor gaps; and a mixed-model `demo/pack.jsonl` bug caught on a fresh Docker clone. All are now fixed with regression tests.
>
> Remaining honest limits: synthetic PDFs are cleaner than real lab PDFs; 31 real images use blind AI-made labels; the simulated caregiver never errs; WhatsApp media/replies are simulated locally; the audit anchor sits on the same disk; and no real family data enters without zero-retention, consent, and encryption at rest.
>
> Everything is on GitHub — `docker compose up --build` (`CARELEDGER_DEMO=1`) and `demo load` work on a fresh clone with no API key. The build was AI-assisted and AI-reviewed; every trade-off and every line is mine to defend. Thanks for watching.
