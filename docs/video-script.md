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
- **`[pause — 1s]` / `[pause — 2s]`** — Stop talking and breathe. Pauses make you sound calm and senior — and give the viewer a second to see what just appeared on screen.
- **`[ACTION: ...]`** — Click, type, drag, or switch tabs at that exact moment.
- **Bold words** — Light vocal stress / punch word.
- `—` — Quick half-beat conversational breath.

> **Voice tip before hitting Record:** Talk like you're walking a sharp colleague through your screen over Zoom — not reading an essay. Every quoted line is written to be read straight out loud as-is.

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
> A few months ago, my mom — she's 55, we live in South Delhi — started getting heavy breathing just climbing the stairs at home. We took her to a doctor, and after checking her chest, his very first question was, `[short pause]` *"Do you have her last few blood reports? I want to see her haemoglobin and thyroid trend over the past year."* `[pause — 1s]`
>
> She'd done those tests — a home-collection CBC, a thyroid panel near Saket, and an older printout in a plastic folder we left at home. I sat in that clinic scrolling through months of WhatsApp forwards and blurry photos, unsure which report was March and which was October. The doctor couldn't trust a single trend — so he just re-ordered everything. `[pause — 1.5s]`
>
> `[HOW: Calm, grounded — land the last word cleanly.]`  
> That's the problem behind CareLedger. The reports exist, they're just scattered — and when it counts, nobody can **trust** the history. `[pause — 1.5s]`

---

### 0:50 – 1:30 | Governance at the Door (The Privacy Rule)

**[ACTION: Switch to Browser Tab 1 — CareLedger Inbox (`http://127.0.0.1:8000`).]**  
**[HOW: Clear, deliberate — show privacy is enforced in code, not promises.]**

**SAY:**
> One deliberate rule up front — I am **not** uploading my mom's real reports here. `[pause — 1s]`
>
> This build uses a free-tier vision model whose provider may read what we send. So a **source guard** enforces privacy right at intake. Watch what happens if I drop in an unapproved photo.
>
> `[ACTION: Drag var/unapproved_photo.png into the Inbox dropzone. Pause 1.5s as the red refusal banner and "Not accepted" pill appear.]`
>
> `[HOW: Point cursor at the red banner.]`  
> Refused right at the door. `[short pause]` Only signed synthetic reports, privacy-checked EkaCare dataset images, or the ten committed demo files matched by exact SHA-256 bytes get through. Everything else is blocked — we keep only its fingerprint and why it was refused. `[pause — 1.5s]`

---

### 1:30 – 2:40 | Why It's Hard & Market Gap

**[ACTION: Switch to Browser Tab 2 — `demo/files/basic_1.pdf`, `demo/files/resent.pdf`, and tilted `demo/files/photo.png` side by side.]**  
**[HOW: Conversational, crisp — use natural pauses between the five points.]**

**SAY:**
> Why isn't this just a weekend LLM wrapper? Five things break naive extraction on Indian lab reports. `[pause — 1s]`
>
> `[ACTION: Sweep cursor across the three reports.]`  
> First, the formats are chaotic — clean digital PDFs, crooked WhatsApp snaps, two reports stuck in one PDF, or one report split across two photos. `[short pause]`  
> Second, test names are all over the place — *Haemoglobin*, *Hb*, *HGB* — sometimes printed twice in different units, or right next to older columns. `[short pause]`  
> Third, families re-forward the same report in different files, while labs send **amended** reports where just one number changed. `[short pause]`  
> Fourth, both parents often get tested the same day at the same lab — mixing them up is a silent clinical error. `[short pause]`  
> And fifth, vision models drift across rows and pull the neighbour's number. `[pause — 1s]`
>
> `[HOW: Slow down slightly.]`  
> Existing apps like Eka Care, ABHA apps, and lab portals either lock you into one chain or run black-box extraction with zero row-level proof. And in medical history, a confident **silent error** is worse than nothing. `[pause — 2s]`

---

## Part 2 — System Design (5–6 min | 2:40 – 8:20)

### 2:40 – 3:15 | Core Promise & High-Level Architecture

**[ACTION: Switch to Browser Tab 3 — `README.md` scrolled cleanly to the Mermaid architecture diagram.]**  
**[HOW: Slow down and speak clearly on the core promise.]**

**SAY:**
> Everything in CareLedger defends **one** core promise. `[pause — 1s]`
>
> `[HOW: Slow, deliberate, clear.]`  
> **"Every value in the doctor brief traces back to a highlighted spot on the original report, and to a caregiver's verification."** `[pause — 1.5s]`
>
> `[HOW: Crisp, matter-of-fact.]`  
> The stack is FastAPI, PostgreSQL 16, and a React TypeScript UI whose API types are generated from OpenAPI and pinned by a contract test. Behind that sit a content-addressed file store, a hash-chained audit log, and Docker Compose running Postgres, migrations, the API, and the worker. `[pause — 1s]`

---

### 3:15 – 4:30 | Durable Runner, 4-Step Pipeline & Audit Chain

**[ON SCREEN]** Keep the Mermaid diagram visible; trace left to right with your mouse as you talk.  
**[HOW: Steady, clear — pause briefly after each step so it's easy to follow.]**

**SAY:**
> Let's trace it left to right. `[short pause]` Documents enter through web upload or a signed WhatsApp webhook. Once the **source guard** approves a file, intake stores it by SHA-256 hash, takes a Postgres advisory lock against simultaneous duplicates, mints a 32-byte **document key**, and queues step one. `[pause — 1s]`
>
> A hand-built Postgres queue runs four idempotent steps with `SKIP LOCKED`, fenced lease tokens, heartbeats, and delayed retries for quota waits. `[short pause]`
>
> `[ACTION: Hover over steps 1 → 4 on the diagram.]`  
> Step one, **pages**, renders each page to PNG and hashes its pixels.  
> Step two, **words**, reads the PDF text layer, or runs RapidOCR on photos and scans.  
> Step three, **extract**, calls Gemini 3.5 Flash-Lite to cite **exact OCR word IDs**, checks same-row geometry with leave-one-out tilt slopes, allows at most **one** bounded re-ask on failed rows, and on digital PDFs runs an independent **pixel read** under each value.  
> Step four, **route**, splits multi-report PDFs, resolves the patient, links resents and amendments, and evaluates **14 deterministic gates**. `[pause — 1s]`
>
> Every state change appends to a trigger-protected, hash-chained **audit log** storing only HMAC fingerprints — never plaintext values — and syncs an external audit anchor file after every commit. `[pause — 1.5s]`

---

### 4:30 – 6:20 | Live Walkthrough: One Value End to End

**[ACTION: Switch to Terminal window.]**  
**[HOW: Energetic, practical — narrate live as things happen.]**

**SAY:**
> Let's watch **one value** run end to end. I'll send this test photo — tilted three degrees and slightly blurred like a phone snap — through our WhatsApp simulator as Mum.
>
> `[ACTION: Run in Terminal:]`
> ```powershell
> $env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\careledger"
> $env:WHATSAPP_APP_SECRET = "demo-whatsapp-secret"
> uv run python -m careledger.whatsapp.simulator send demo/files/photo.png --from 919800000001
> ```
> `[pause — 2s while webhook returns 200 and CareLedger prints the reply line.]`
>
> The webhook verifies Meta's SHA-256 signature over the raw body, enforces a 1-megabyte cap, drops unknown numbers keeping only a hash, and deduplicates by message ID. `[short pause]` And there's CareLedger's reply.
>
> `[ACTION: Switch to Browser Tab 1 — Inbox. Point to the new top row.]`  
> Back in **Inbox**, right at the top, it arrived from **WhatsApp, Mum**, with a green **Ready to review** badge. Let's open **Review**.
>
> `[ACTION: Click "Review extracted values →". Pause 1.5s so the viewer takes in the split view.]`
>
> `[HOW: Slow down — point left to the crop, then right to the card.]`  
> On the left is the original tilted photo with the row highlighted in teal. On the right is the value card — high contrast, 44-pixel targets, full keyboard controls. `[short pause]` And notice the reason box — photos **never** auto-check, so a person always looks. `[pause — 1s]`
>
> Review enforces four safety guards. `[short pause]` Keyboard shortcuts — `Enter` verifies, `E` edits, `R` rejects, `S` skips — carry a **300-millisecond settle guard** against rapid-tapping. Optimistic version locking returns a `409` on collisions. Values with **no highlighted spot** can't be verified at all. And if a report's date is missing or ungrounded, Review prompts once per report — decision 77. `[pause — 1s]`
>
> Everything matches the page — I'll hit `Enter`.
>
> `[ACTION: Press Enter. Pause 1s as the green "Verified" toast appears.]`
>
> Verified. Now let's check Sushila Devi's **Doctor brief**.
>
> `[ACTION: Click "Sushila Devi" → "Doctor brief →". Pause 1.5s.]`
>
> `[HOW: Calm, confident — point to the green banner, red flag pills, and amber links.]`  
> This is a clean, printable handover of **verified values only** — never auto-checked, never undated, never unhighlighted. Each row cites the report, page, and caregiver, flags abnormal results, and shows an amber link whenever newer auto-checked values still await a person. `[pause — 1.5s]`

---

### 6:20 – 8:20 | Bounded Agency, the 14 Gates & Grouping

**[ACTION: Click "Sushila Devi" in the top nav to open her Timeline.]**  
**[HOW: Clear, steady — explain how trust is earned and revoked.]**

**SAY:**
> So where does automation actually save time? `[short pause]` Through **bounded agency**. The model proposes values, with at most **one** re-ask. Deterministic code decides what's trustworthy. And a human decides clinical truth. `[pause — 1s]`
>
> `[ACTION: Point to the legend pill (teal dot vs hollow amber dot), then hover over a shaded amber row from basic_4.]`  
> On clean digital PDFs, CareLedger fingerprints each lab's layout. Once a caregiver verifies **three clean reports** — five or more values, zero corrections, zero rejected real rows — that layout earns trust. On report four, normal values passing **all 14 gates** appear on the Timeline as **auto-checked** — these hollow amber dots and shaded rows — clearly labelled, and still kept out of the Doctor brief. `[pause — 1s]`
>
> `[ACTION: Switch to Browser Tab 4 — basic_4's Trace page (/documents/<basic_4_id>/trace). Scroll to the 14-gate matrix.]`  
> Here in **Trace**, you can inspect every attempt, model call, and all 14 gates — green passes on the five auto-checked rows, and `abnormal` on the three flagged ones. `[short pause]` Three gates carry the heaviest load.
> - First, **table read agrees** — an independent geometric table parser with zero LLM calls must match test, number, unit, range, and flag.
> - Second, **pixels agree** — OCR over the rendered pixels under each value catches even a corrupted PDF text layer.
> - And third, **dates valid** — the collection date must be plausible and grounded to printed words. `[pause — 1s]`
>
> Abnormal values, photos, qualitative results, low-confidence OCR, and regrouped values always stop for a person — with a sticky regrouped flag surviving re-routes. One correction or unique-row rejection immediately revokes trust and returns open auto-checked values to review. `[pause — 1s]`
>
> Finally, grouping splits multi-report PDFs by header, auto-assigns a patient **only** on an exact unique match in the patient field — never a referring doctor — and asks *"Same report?"* side by side for split files. `[pause — 2s]`

---

## Part 3 — Tradeoffs (3–4 min | 8:20 – 11:50)

### 8:20 – 10:35 | Six Key Decisions, Alternatives & What Would Change My Mind

**[ACTION: Switch to Browser Tab 5 — `docs/decisions/README.md`, scrolling slowly as you talk through the six decisions.]**  
**[HOW: Thoughtful, pragmatic, conversational — like explaining engineering judgment to a peer, never rushing.]**

**SAY:**
> Every major architecture choice sits append-only in this 78-entry decision log, with alternatives and what would make me change course. Six really shaped the build. `[pause — 1s]`
>
> **First**, I picked Gemini 3.5 Flash-Lite by measuring it. I ran 24 pages across five free vision models — Flash-Lite, Gemma 4 31B, two NVIDIA NIM models, OpenRouter Gemma, and Mistral. `[short pause]` Only Flash-Lite finished — 95% F1, zero silent errors, 4.9 seconds a call — while the rest hit 503s, safety-screening outages, rate limits, or refused keys. I'd switch the day a reliable zero-retention model beats it on accuracy, silent errors, and uptime. `[pause — 1s]`
>
> **Second**, I make the model cite OCR word IDs instead of drawing boxes, and I chose RapidOCR over PaddleOCR. Vision-LLM boxes drift, whereas word IDs make provenance exact; and RapidOCR ran 8 to 24 seconds on CPU versus PaddleOCR's 6 to 11 minutes. I'd only drop word IDs if a model matched OCR's word-level accuracy natively. `[pause — 1s]`
>
> **Third**, I run three orthogonal reads — the model, a geometric table parser, and pixel OCR — instead of two LLMs. Two LLMs make the same mistakes and burn double quota; these fail independently. The trade-off is that unseen layouts auto-check **zero percent**, trading extra clicks for safety. `[pause — 1s]`
>
> **Fourth**, I wrote a roughly 200-line Postgres job runner with `SKIP LOCKED` and fenced leases instead of pulling in DBOS or Temporal — zero lock-in and easy to debug. I'd only move to Temporal for multi-service or week-long workflows. `[pause — 1s]`
>
> **Fifth**, I keep photos out of auto-check and keep the Doctor brief strictly human-only. That means more clicks on phone snaps for zero silent photo errors — and I wouldn't relax it without large real Indian photo benchmarks proving near-zero error. `[pause — 1s]`
>
> **And sixth**, I paired per-document HMAC crypto-erasure with the Source Guard. Erasing a document destroys its key and updates trust without breaking the audit chain. Before taking real family data in production, we'd still need a zero-retention contract, consent, KMS encryption at rest, and remote audit anchoring. `[pause — 1.5s]`

---

### 10:35 – 11:50 | Evaluation Numbers & AI-Assisted Workflow

**[ACTION: Flip to `eval/RESULTS.md` (point lightly to the table), then scroll to `AI_USAGE.md`.]**  
**[HOW: Direct, grounded — comfortable stating limits right beside strong numbers.]**

**SAY:**
> Here are the measured numbers on live Gemini 3.5 Flash-Lite — and what they **don't** prove yet. `[pause — 0.5s]`
>
> On **silent errors** — wrong auto-checked values — across **24 known-layout synthetic reports**, **39%** of values, 111 values on 18 reports, auto-checked with **zero** silent errors. Even so, the 95% upper bound is still **up to 17% of reports**, stated plainly. Across **12 new layouts** and **31 real EkaCare images**, **zero percent** auto-checked safely. `[pause — 1s]`
>
> On the model read alone, F1 was **100%** on known layouts, **86%** on new layouts, and **93%** on real images — 90% precision and 97% recall, with extras mostly real S.I. or older cumulative rows rejected in review. `[short pause]` Two uncached runs over 10 pages changed **zero of 115 values**. Grouping handled **25 of 25** edge cases and **40 of 40** header patients with zero mix-ups, and fault injection caught **20 of 20** planted faults on a trusted layout. `[pause — 1s]`
>
> `[ACTION: Switch to AI_USAGE.md.]`  
> One quick note on how I used AI — the full write-up, instruction files, skills, and session exports are all here in the repo. I separated spec, TDD, and fresh-context independent reviews, used workflow and UI skills including UI/UX Pro Max, pulled live docs through Context7 MCP, and locked every convention into CI — vocabulary and CSS guards, OpenAPI-to-TypeScript contract checks, 54 Vitest tests, and Playwright browser tests. `[pause — 2s]`

---

## Part 4 — Failure Modes (2 min | 11:50 – 14:10)

### 11:50 – 13:05 | Three Live Failure Demos

**[ACTION: Switch back to Terminal window.]**  
**[HOW: Show, pause, explain — let the real output speak.]**

**SAY:**
> Now let's break it on purpose — three live failure demos on the real pipeline and database. `[short pause]`
>
> First, let's simulate a misaligned row.
>
> `[ACTION: Run in Terminal:]`
> ```powershell
> uv run python -m careledger.demo misaligned
> ```
> `[pause — 2s until output appears. Point to "not_same_row" and "re-ask".]`
>
> Here, the model pulled row two's number for row one's test. Row-geometry grounding catches that it's **not on the same row**, runs **one** bounded re-ask, and holds the value in review with its crop. `[pause — 1s]`
>
> Second, let's test a resent report.
>
> `[ACTION: Run in Terminal:]`
> ```powershell
> uv run python -m careledger.demo resent
> ```
> `[pause — 2s until output appears. Point to "already_shown".]`
>
> The exact same report arrives in a different file and layout, so simple file hashing misses it. Matching on the exact lab, date, patient, and set of test values links it as a **resent report** so nobody reviews it twice. Change even one number and it becomes an **amendment** flagging *"changed from X"* — and whenever it's unsure, it asks *"Same report?"*. `[pause — 1s]`
>
> Third, let's kill a worker mid-job.
>
> `[ACTION: Run in Terminal:]`
> ```powershell
> uv run python -m careledger.demo kill-worker
> ```
> `[pause — 3s until killed PID, attempt 2, and "rejected (fenced)" print. Point to those lines.]`
>
> A real worker claims the words step on a 5-second lease and gets killed mid-flight. After the lease expires, worker two finishes attempt two. When the dead worker's stale token tries to commit, Postgres rejects it — **fenced out** against zombie overwrites. And for free-tier 429 rate limits, our quota demo reschedules the job with a delay without burning an attempt. `[pause — 1.5s]`

---

### 13:05 – 14:10 | Bugs Caught, Honest Limits & Close

**[ACTION: Switch to Browser Tab 6 — GitHub repo (`https://github.com/embercult/careledger`), hovering briefly over `docs/reviews/` and the green CI badge.]**  
**[HOW: Direct, honest, unhurried — strong confident close.]**

**SAY:**
> Two things to be straight about before I wrap up — what broke during development, and what's still limited. `[pause — 1s]`
>
> Reviews, evals, and fresh-clone checks caught real bugs I missed — a self-grading eval, an 8-hour timeout hang, a fault harness that only tested **1 of 20** and led directly to adding the pixel-read gate, a two-column header matching a referring doctor, 43 undated values fixed in decision 77, sticky re-route and worker-anchor gaps, and a mixed-model demo-pack bug caught on a fresh Docker clone. `[short pause]` Every single one is fixed with regression tests. `[pause — 1.5s]`
>
> And the honest limits that remain — synthetic PDFs are cleaner than real ones, our 31 EkaCare images use blind AI-made labels, the simulated caregiver never errs, WhatsApp media and replies are simulated locally, and the audit anchor sits on the same disk. `[short pause]` Real family data stays blocked until zero-retention contracts, consent, and encryption at rest exist. `[pause — 1.5s]`
>
> `[HOW: Warm, grounded close.]`  
> Everything is on GitHub — both Docker Compose in demo mode and our local demo loader work on a fresh clone with zero API keys. The build was AI-assisted and AI-reviewed, and every trade-off and every line is mine to defend. `[short pause]` Thanks for watching.
