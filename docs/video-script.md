# CareLedger — Spoken Video Script (12–15 minutes)

**Track:** Build at Damco — Engineer Track  
**Required sections & timings:**
- **Part 1 — Problem Framing (2–3 min):** 0:00 – 2:40
- **Part 2 — System Design (5–6 min):** 2:40 – 8:20
- **Part 3 — Tradeoffs (3–4 min):** 8:20 – 11:50
- **Part 4 — Failure Modes (2 min):** 11:50 – 14:10

**Numbers source:** Verified directly from [`eval/RESULTS.md`](../eval/RESULTS.md), [`eval/MODELS.md`](../eval/MODELS.md), [`README.md`](../README.md), and [`docs/decisions/README.md`](decisions/README.md).

---

## How to Read This Script (Delivery Key)

Read out loud **only the quoted lines** (`>`). Never read the bracketed tags — they tell you *when* to pause, *what* to click, and *how* to sound:

- **`[HOW: ...]`** — Vocal energy and pace for the next block (e.g., *warm & storytelling*, *slow down*, *matter-of-fact*, *candid*).
- **`[pause — 1s]` / `[pause — 2s]`** — Actually stop talking and breathe. Pauses make you sound calm and senior — and let the viewer read what just appeared on screen.
- **`[ACTION: ...]`** — Click, type, drag, or switch tabs at that exact moment.
- **Bold words** — Light vocal stress / punch word.
- `—` — Quick half-beat conversational breath.

> **Voice tip before hitting Record:** Talk like you're walking a sharp colleague through your screen on Zoom — not reading an essay. Breathe at every `[pause]`, and never rush past terminal output.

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

*(For an uncluttered recording, your live local DB is pre-seeded with just the 4 baseline reports `basic_1`–`basic_4`: `basic_1`–`basic_3` verified so the layout is trusted (`clean=3`), `basic_4` holding 5 `auto_checked` values + 3 verified abnormal values, and an empty Review queue so `photo.png` appears #1 immediately when sent via WhatsApp.)*

**Browser tabs to have open (logged in as `Viplav`, hard-refresh `Ctrl+Shift+R`):**
1. **Tab 1:** CareLedger Inbox (`http://127.0.0.1:8000`) — keep `var/unapproved_photo.png` open in a File Explorer corner ready to drag in at 0:50.
2. **Tab 2:** Three demo lab reports side by side (`demo/files/basic_1.pdf`, `demo/files/resent.pdf`, and tilted `demo/files/photo.png`).
3. **Tab 3:** `README.md` showing the Mermaid architecture diagram and green CI badge.
4. **Tab 4:** `basic_4`'s Trace page (`http://127.0.0.1:8000/documents/<basic_4_id>/trace`) showing all 14 gates.
5. **Tab 5:** `docs/decisions/README.md`, `eval/RESULTS.md`, `eval/MODELS.md`, `AI_USAGE.md`, and `.claude/`.
6. **Tab 6:** GitHub repo (`https://github.com/embercult/careledger`) + green GitHub Actions CI run.

> **Quick memory check on the opening story:** Written around taking your mom (55, South Delhi) to a doctor for heavy breathing without her old records. Tweak any tiny detail so it matches your exact memory if they ask in the Q&A.

---

## Beat Sheet (At a Glance)

| Section | Time | Beat | On screen |
|---|---|---|---|
| **1. Problem Framing (2–3 min)** | 0:00 – 0:50 | Lived hook | Camera / phone gallery of forwarded reports |
| | 0:50 – 1:30 | Privacy rule at intake | Inbox refusing `var/unapproved_photo.png` |
| | 1:30 – 2:40 | Why it's hard & market gap | Two lab layouts + tilted photo side by side |
| **2. System Design (5–6 min)** | 2:40 – 3:15 | Core promise & stack | `README.md` Mermaid architecture diagram |
| | 3:15 – 4:30 | Durable runner, pipeline & audit log | Architecture diagram / pipeline steps |
| | 4:30 – 6:20 | Live walkthrough: 1 value end to end | `whatsapp.simulator` (`photo.png`) → Inbox → Review crop → `Enter` → Doctor brief |
| | 6:20 – 8:20 | Bounded agency, 14 gates & grouping | Timeline (`basic_4.pdf`) → Trace view (14 gates) → Grouping |
| **3. Tradeoffs (3–4 min)** | 8:20 – 10:35 | Six core architecture trade-offs | `docs/decisions/README.md` (039/076, 004/036, 007/073, 015, 010/017, 025/026) |
| | 10:35 – 11:50 | Evaluation numbers & AI workflow | `eval/RESULTS.md`, `eval/MODELS.md`, `AI_USAGE.md` |
| **4. Failure Modes (2 min)** | 11:50 – 13:05 | Three live failure demos | `demo misaligned`, `demo resent`, `demo kill-worker` (+ `demo quota`) |
| | 13:05 – 14:10 | Bugs caught, honest limits & close | `docs/reviews/`, `RESULTS.md` limitations, GitHub repo URL |

---

## Part 1 — Problem Framing (2–3 min | 0:00 – 2:40)

### 0:00 – 0:50 | The Lived Problem

**[ON SCREEN]** You on camera (or a phone gallery of scattered WhatsApp lab photos).  
**[HOW: Warm, unhurried, storytelling — talk like you're telling a friend, not pitching.]**

**SAY:**
> Hi, I'm Viplav — and this is **CareLedger**. `[pause — 1s]`
>
> A few months ago, my mom — she's 55, we live in South Delhi — started getting heavy breathing just climbing the stairs at home. We took her to a doctor, and after checking her chest, his very first question was: `[short pause]` *"Do you have her last few blood reports? I want to see her haemoglobin and thyroid trend over the past year."* `[pause — 1s]`
>
> She'd done those tests — a home-collection CBC, a thyroid panel near Saket, an older printout in a plastic folder we left at home. I sat in that clinic scrolling through months of WhatsApp forwards and blurry photos, unsure which report was March and which was October. The doctor couldn't trust a single trend — so he just re-ordered everything. `[pause — 1.5s]`
>
> `[HOW: Calm, grounded — land the last word cleanly.]`  
> That's CareLedger: the reports exist, they're just scattered — and when it counts, nobody can **trust** the history. `[pause — 1.5s]`

---

### 0:50 – 1:30 | Governance at the Door (The Privacy Rule)

**[ACTION: Switch to Browser Tab 1 — CareLedger Inbox (`http://127.0.0.1:8000`).]**  
**[HOW: Clear, deliberate — show privacy is enforced in code, not promises.]**

**SAY:**
> One deliberate rule up front: I am **not** uploading my mom's real reports here. `[pause — 1s]`
>
> This build uses a free-tier vision model whose provider may read what we send. So a **source guard** enforces privacy at intake. Watch what happens if I drop in an unapproved photo.
>
> `[ACTION: Drag var/unapproved_photo.png into the Inbox dropzone. Pause 1.5s as the red refusal banner and "Not accepted" pill appear.]`
>
> `[HOW: Point cursor at the red banner.]`  
> Refused at the door. `[short pause]` Only signed synthetic reports, privacy-checked EkaCare dataset images, or the ten committed demo files matched by SHA-256 bytes get through. Everything else is blocked — we keep only its fingerprint and refusal reason. `[pause — 1.5s]`

---

### 1:30 – 2:40 | Why It's Hard & Market Gap

**[ACTION: Switch to Browser Tab 2 — `demo/files/basic_1.pdf`, `demo/files/resent.pdf`, and tilted `demo/files/photo.png` side by side.]**  
**[HOW: Conversational, crisp — use natural pauses between the five points.]**

**SAY:**
> Why isn't this just a weekend LLM wrapper? Five things break naive extraction on Indian lab reports. `[pause — 1s]`
>
> `[ACTION: Sweep cursor across the three reports.]`  
> First, chaotic formats — digital PDFs, tilted WhatsApp snaps, two reports in one PDF, or one report split across two photos. `[short pause]`  
> Second, messy naming — *Haemoglobin*, *Hb*, *HGB*, sometimes printed twice in different units or next to older cumulative columns. `[short pause]`  
> Third, families re-forward the same report in different files, while labs send **amended** reports changing one number. `[short pause]`  
> Fourth, both parents get tested the same day at the same lab — mixing them up is a silent clinical error. `[short pause]`  
> And fifth, vision models drift across rows and pull the neighbour's number. `[pause — 1s]`
>
> `[HOW: Slow down slightly.]`  
> Existing apps like Eka Care, ABHA apps, and lab portals either lock you into one chain or run black-box extraction with zero row-level proof. In medical history, a confident **silent error** is worse than nothing. `[pause — 2s]`

---

## Part 2 — System Design (5–6 min | 2:40 – 8:20)

### 2:40 – 3:15 | Core Promise & High-Level Architecture

**[ACTION: Switch to Browser Tab 3 — `README.md` scrolled cleanly to the Mermaid architecture diagram.]**  
**[HOW: Slow down and speak clearly on the core promise.]**

**SAY:**
> Everything here defends **one** core promise: `[pause — 1s]`
>
> `[HOW: Slow, deliberate, clear.]`  
> **"Every value in the doctor brief traces back to a highlighted spot on the original report, and a caregiver's verification."** `[pause — 1.5s]`
>
> `[HOW: Crisp, matter-of-fact.]`  
> The stack is FastAPI, PostgreSQL 16, a React TypeScript UI with OpenAPI-generated types pinned by a contract test, a content-addressed file store, a hash-chained audit log, and Docker Compose running Postgres, migrations, API, and worker. `[pause — 1s]`

---

### 3:15 – 4:30 | Durable Runner, 4-Step Pipeline & Audit Chain

**[ON SCREEN]** Keep the Mermaid diagram visible; trace left to right with your mouse as you talk.  
**[HOW: Steady, clear — pause briefly after each step so it's easy to follow.]**

**SAY:**
> Tracing left to right: `[short pause]` documents enter via web upload or a signed WhatsApp webhook. Once the **source guard** approves a file, intake stores it by SHA-256 hash, takes a Postgres advisory lock against simultaneous duplicates, mints a 32-byte **document key**, and enqueues step one. `[pause — 1s]`
>
> A hand-built Postgres queue runs four idempotent steps using `SKIP LOCKED`, fenced lease tokens, heartbeats, and `run_after` quota waits: `[short pause]`
>
> `[ACTION: Hover over steps 1 → 4 on the diagram.]`  
> One, `pages` renders each page to PNG and hashes its pixels.  
> Two, `words` reads the PDF text layer on digital PDFs, or RapidOCR on photos and scans.  
> Three, `extract` calls `gemini-3.5-flash-lite` to cite **exact OCR word IDs**, checks same-row geometry with leave-one-out tilt slopes, allows at most **one** bounded re-ask on failed rows, and on digital PDFs runs a **pixel read** OCR pass under each value.  
> Four, `route` splits multi-report PDFs, resolves patients, links resents and amendments, and runs **14 deterministic gates**. `[pause — 1s]`
>
> Every state change appends to a trigger-protected, hash-chained **audit log** storing only HMAC fingerprints under the document key — never plaintext values — and syncs `audit_anchor` after every API or worker commit. `[pause — 1.5s]`

---

### 4:30 – 6:20 | Live Walkthrough: One Value End to End

**[ACTION: Switch to Terminal window.]**  
**[HOW: Energetic, practical — narrate live as things happen.]**

**SAY:**
> Let's watch **one value** run end to end. I'll send `demo/files/photo.png` — tilted three degrees and slightly blurred like a phone snap — through the WhatsApp simulator as Mum.
>
> `[ACTION: Run in Terminal:]`
> ```powershell
> $env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\careledger"
> $env:WHATSAPP_APP_SECRET = "demo-whatsapp-secret"
> uv run python -m careledger.whatsapp.simulator send demo/files/photo.png --from 919800000001
> ```
> `[pause — 2s while webhook returns 200 and CareLedger prints the reply line.]`
>
> The webhook verifies Meta's `X-Hub-Signature-256` over the raw body, enforces a 1-megabyte cap, drops unknown numbers keeping only a hash, and deduplicates by message ID. `[short pause]` There's CareLedger's reply.
>
> `[ACTION: Switch to Browser Tab 1 — Inbox. Point to the new top row.]`  
> In **Inbox**, right at the top: **WhatsApp · Mum**, green **Ready to review** pill. Let's open **Review**.
>
> `[ACTION: Click "Review extracted values →". Pause 1.5s so the viewer takes in the split view.]`
>
> `[HOW: Slow down — point left to the crop, then right to the card.]`  
> Left side: the original tilted photo with the exact row highlighted in teal. Right side: the extracted value card — WCAG AA contrast, 44-pixel targets, built for quick keyboard checks. Notice the reason box: photos **never** auto-check — a person always looks. `[pause — 1s]`
>
> Review also carries four safety guards. `[short pause]` You can fly through with keyboard shortcuts — `Enter` verifies, `E` edits, `R` rejects, `S` skips — backed by a **300-millisecond settle guard** so you can't accidentally double-tap through two values. `[short pause]` Optimistic `version` locking returns `409` if two family members collide. Any value with **no highlighted spot** simply cannot be verified. And if a report's collection date is missing or ungrounded, Review asks for it once per report — that's decision 077. `[pause — 1s]`
>
> Matches the page — I'll hit `Enter`.
>
> `[ACTION: Press Enter. Pause 1s as the green "Verified" toast appears.]`
>
> Verified. Now let's check Sushila Devi's **Doctor brief**.
>
> `[ACTION: Click "Sushila Devi" → "Doctor brief →". Pause 1.5s.]`
>
> `[HOW: Calm, confident — point to the green banner, red flag pills, and amber links.]`  
> Clean, printable handover of **verified values only** — never auto-checked, never undated, never unhighlighted. Each row cites the report, page, and caregiver, flags abnormal results, and shows an amber link whenever newer auto-checked values still await a person. `[pause — 1.5s]`

---

### 6:20 – 8:20 | Bounded Agency, the 14 Gates & Grouping

**[ACTION: Click "Sushila Devi" in the top nav to open her Timeline.]**  
**[HOW: Clear, steady — explain how trust is earned and revoked.]**

**SAY:**
> So where does automation actually save time? `[short pause]` **Bounded agency**: the model proposes with at most **one** re-ask; deterministic code decides trustworthiness; a human decides truth. `[pause — 1s]`
>
> `[ACTION: Point to the legend pill (teal dot vs hollow amber dot), then hover over a shaded amber row from basic_4.]`  
> On clean digital PDFs, CareLedger fingerprints each lab's layout. Once a caregiver verifies **three clean reports** — five-plus values, zero corrections, zero rejected real rows — that layout earns trust. On report four, normal values passing **all 14 gates** appear on the Timeline as **auto-checked** — these hollow amber dots and shaded rows — clearly labelled, and still excluded from the Doctor brief. `[pause — 1s]`
>
> `[ACTION: Switch to Browser Tab 4 — basic_4's Trace page (/documents/<basic_4_id>/trace). Scroll to the 14-gate matrix.]`  
> Here in **Trace**, you can audit every attempt, model call, and all 14 gates — green passes across the five auto-checked rows, and `abnormal` on the three flagged ones. `[short pause]` Three gates carry the heaviest load:
> - **`table_read_agrees`** — an independent geometric table parser with zero LLM calls must match test, number, unit, range, and flag.
> - **`pixels_agree`** — OCR directly over rendered pixels under each value catches even a corrupted PDF text layer.
> - **`dates_valid`** — the collection date must be plausible and grounded to printed words. `[pause — 1s]`
>
> Abnormal values, photos, qualitative results, low-confidence OCR, and reopened or regrouped values always stop for a person — with a sticky `regrouped` flag surviving repeated re-routes. One correction or unique-row rejection immediately revokes trust and sends open auto-checked values back to review. `[pause — 1s]`
>
> Finally, `group` splits multi-report PDFs by header, auto-assigns a patient **only** on an exact unique match in the patient field — never referring doctors — and asks *"Same report?"* side by side for split files. `[pause — 2s]`

---

## Part 3 — Tradeoffs (3–4 min | 8:20 – 11:50)

### 8:20 – 10:35 | Six Key Decisions, Alternatives & Reversal Triggers

**[ACTION: Switch to Browser Tab 5 — `docs/decisions/README.md`, scrolling lightly as you cover the six choices.]**  
**[HOW: Thoughtful, pragmatic — sound like an engineer who measured alternatives, not someone defending ego.]**

**SAY:**
> Every major call lives append-only in our 78-entry decision log, with alternatives and what would change my mind. Six define the build. `[pause — 1s]`
>
> **One — `gemini-3.5-flash-lite` by measurement (039, 076).** I added an OpenAI-compatible client and ran 24 pages across five free vision models — Flash-Lite, Gemma 4 31B, two NVIDIA NIM models, OpenRouter Gemma, and Mistral. Only Flash-Lite completed: 95% F1, zero silent errors, 4.9 seconds a call. The others hit 503s, safety-screening outages, rate limits, or refused keys. *Change my mind:* a reliable zero-retention model beating Flash-Lite on F1, silent errors, and uptime. `[pause — 1s]`
>
> **Two — OCR word IDs over LLM boxes, and RapidOCR over PaddleOCR (004, 036).** Vision-LLM boxes drift; word IDs make provenance exact. And RapidOCR ran 8 to 24 seconds on CPU versus PaddleOCR's 6 to 11 minutes. *Change my mind:* an LLM matching OCR's word-level accuracy. `[pause — 1s]`
>
> **Three — three orthogonal reads: Model, Table, and Pixel (007, 073).** Two LLMs fail together and burn double quota; geometric parsing and pixel OCR fail independently. Trade-off: unseen layouts auto-check **0%**, trading clicks for safety. `[pause — 1s]`
>
> **Four — hand-built Postgres runner over DBOS or Temporal (015).** About 200 lines of `SKIP LOCKED` and fenced leases, zero lock-in. *Change my mind:* multi-service or week-long workflows. `[pause — 1s]`
>
> **Five — photos never auto-check and human-only Doctor brief (010, 017).** Higher photo review effort for zero silent photo errors. *Change my mind:* large real Indian photo benchmarks proving near-zero error. `[pause — 1s]`
>
> **Six — per-document HMAC crypto-erasure and Source Guard (025, 026).** Erasing a document destroys its key and updates layout trust without breaking the audit chain. *Before production with real family data:* zero-retention contract, consent, KMS encryption at rest, and remote audit anchoring. `[pause — 1.5s]`

---

### 10:35 – 11:50 | Evaluation Numbers & AI-Assisted Workflow

**[ACTION: Flip to `eval/RESULTS.md`, then briefly show `AI_USAGE.md`.]**  
**[HOW: Crisp, candid — highlight the confidence bound as a sign of rigor.]**

**SAY:**
> Here are the measured numbers on live `gemini-3.5-flash-lite` — and what they don't prove. `[pause — 0.5s]`
>
> On **silent errors** — wrong auto-checked values: across **24 known-layout synthetic reports**, **39%** of values — 111 values on 18 reports — auto-checked with **zero** silent errors, though the 95% upper bound is still **up to 17% of reports**, stated plainly. On **12 new-layout reports** and **31 real EkaCare images**, **0%** auto-checked safely. `[pause — 1s]`
>
> Model read alone: F1 **100%** known, **86%** new, **93%** real images — 90% precision, 97% recall, with extras mostly real S.I. or cumulative rows rejected in review. Uncached variance across 10 pages was **0 of 115 values**. Grouping handled **25 of 25** edge cases and **40 of 40** header patients with zero errors. Fault injection on a trusted layout: **20 planted, 20 caught, 0 escaped**. `[pause — 1s]`
>
> `[ACTION: Show AI_USAGE.md.]`  
> Briefly on my AI workflow — all documented in `AI_USAGE.md`, `AGENTS.md`, `.claude/`, `.agents/`, and `docs/ai-sessions/`. I used adversarial multi-agent separation — spec, TDD, fresh-context reviewers — reusable skills (`superpowers`, `mattpocock-skills`, and `ui-ux-pro-max` in `.claude/skills/`), Context7 MCP for live docs, and hard CI guardrails: `test_vocabulary.py` pins our 69-term glossary and CSS classes, `test_openapi_contract.py` pins API types, and 54 Vitest plus Playwright E2E tests back every UI change. `[pause — 2s]`

---

## Part 4 — Failure Modes (2 min | 11:50 – 14:10)

### 11:50 – 13:05 | Three Live Failure Demos

**[ACTION: Switch back to Terminal window.]**  
**[HOW: Show, pause, explain — let the real output speak.]**

**SAY:**
> Now let's break it on purpose — three live failure demos on the real pipeline and database. `[short pause]`
>
> First, `demo misaligned`.
>
> `[ACTION: Run in Terminal:]`
> ```powershell
> uv run python -m careledger.demo misaligned
> ```
> `[pause — 2s until output appears. Point to "not_same_row" and "re-ask".]`
>
> The model pulled row two's number for row one's test. Row-geometry grounding catches `not_same_row`, runs **one** bounded re-ask, and holds the value in review with its crop. `[pause — 1s]`
>
> Second, `demo resent`.
>
> `[ACTION: Run in Terminal:]`
> ```powershell
> uv run python -m careledger.demo resent
> ```
> `[pause — 2s until output appears. Point to "already_shown".]`
>
> Same report, different file and layout — bypassing file hashes. Exact lab, date, patient, and `(test, value)` matching links it as a **resent report** so nobody reviews it twice. Change one number and it becomes an **amendment** flagging *"changed from X"*; when unsure, it asks *"Same report?"*. `[pause — 1s]`
>
> Third, `demo kill-worker`.
>
> `[ACTION: Run in Terminal:]`
> ```powershell
> uv run python -m careledger.demo kill-worker
> ```
> `[pause — 3s until killed PID, attempt 2, and "rejected (fenced)" print. Point to those lines.]`
>
> A real worker claims `words` on a 5-second lease and gets killed mid-step. After the lease expires, worker two finishes attempt 2. When the dead worker's old token tries to commit, Postgres rejects it — **fenced out** against zombie overwrites. And for free-tier 429s, `demo quota` reschedules via `run_after` without burning an attempt. `[pause — 1.5s]`

---

### 13:05 – 14:10 | Bugs Caught, Honest Limits & Close

**[ACTION: Switch to Browser Tab 6 — GitHub repo (`https://github.com/embercult/careledger`), hovering briefly over `docs/reviews/` and the green CI badge.]**  
**[HOW: Direct, honest, unhurried — strong confident close.]**

**SAY:**
> Two things to be straight about before I wrap up: what broke during development, and what's still limited. `[pause — 1s]`
>
> Reviews, evals, and fresh-clone checks caught real bugs I missed. `[short pause]` A self-grading eval, and an 8-hour timeout hang. A fault harness that revoked trust on fault one and only tested **1 of 20** — fixing that exposed four text-layer escapes and directly led to building `pixels_agree`. `[short pause]` A two-column header matching a referring doctor. Forty-three undated values on real images, now fixed in decision 077. Sticky re-route and worker-anchor gaps — and a mixed-model `demo/pack.jsonl` bug caught on a fresh Docker clone. `[short pause]` Every single one is fixed with regression tests. `[pause — 1.5s]`
>
> And the honest limits that remain. `[short pause]` Synthetic PDFs are cleaner than messy real ones, and our 31 EkaCare images use blind AI-made labels. The simulated caregiver never errs. WhatsApp media and replies are simulated locally, and the audit anchor sits on the same disk. `[short pause]` Real family data stays blocked until zero-retention contracts, consent, and encryption at rest are in place. `[pause — 1.5s]`
>
> `[HOW: Warm, grounded close.]`  
> Everything is on GitHub — `docker compose up --build` (`CARELEDGER_DEMO=1`) and `demo load` both work on a fresh clone with zero API keys. The build was AI-assisted and AI-reviewed; every trade-off and every line is mine to defend. `[short pause]` Thanks for watching.
