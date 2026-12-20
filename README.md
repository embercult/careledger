# CareLedger

[![CI](https://github.com/embercult/careledger/actions/workflows/ci.yml/badge.svg)](https://github.com/embercult/careledger/actions/workflows/ci.yml)

**Walkthrough video:** https://youtu.be/Tke4om8Jcl8

A trustworthy record of a family's scattered lab reports. A model reads each report, code checks every value
against the page, and a caregiver confirms it. **Every value shown to a doctor traces back to a highlighted spot
on the original report and to a caregiver's verification.**

The words used here (Value, Report, Caregiver, Auto-checked, Verified, …) are defined in [`CONTEXT.md`](CONTEXT.md).
Design, decisions and reviews are in [`docs/`](docs/): start with the
[design](docs/specs/2026-12-17-careledger-design.md) and the [decision log](docs/decisions/README.md).
AI tools, configs, workflow and session exports are documented in [`AI_USAGE.md`](AI_USAGE.md).

## Quick Tour (2 Minutes)

- **Run with zero API keys:** `docker compose up --build` (with `CARELEDGER_DEMO=1`) or `python -m careledger.demo load` replays Gemini's recorded answers from `demo/pack.jsonl` into the live UI and passes `python -m careledger.audit verify`.
- **Inspect safety & trade-offs:** [`eval/RESULTS.md`](eval/RESULTS.md) (3 live slices + 20/20 planted faults caught), [`eval/MODELS.md`](eval/MODELS.md) (5-model bake-off), and [`docs/decisions/README.md`](docs/decisions/README.md) (78 append-only decisions with alternatives & reversal triggers).
- **Inspect AI-assisted engineering:** [`AI_USAGE.md`](AI_USAGE.md) (6-deliverable index, context-engineering patterns, 8 real AI defects caught and fixed), [`.claude/`](.claude/), [`.agents/`](.agents/), [`docs/ai-sessions/`](docs/ai-sessions/README.md), and 133+ un-squashed commits on `main`.

## Architecture

```mermaid
flowchart LR
    IN["Web Upload / Signed WhatsApp Webhook"] --> SG["Source Guard (Signed QR / Privacy-Checked Dataset / Demo SHA-256)"]
    SG -->|Refused| REF["Refused Log (Fingerprint + Reason Only)"]
    SG -->|Approved| STORE["Content-Addressed Store + Document HMAC Key"]
    STORE --> Q["Postgres 16 Step Queue (SKIP LOCKED + Fenced Leases)"]
    Q --> P1["1. pages (PNG + Pixel Hash)"]
    P1 --> P2["2. words (PDF Text Layer or RapidOCR)"]
    P2 --> P3["3. extract (Model Read + Row Grounding + 1 Re-Ask + Pixel Read)"]
    P3 --> P4["4. route (Group, Patient Match, Amendments + 14 Gates)"]
    P4 -->|All 14 Gates Pass & Trusted Layout| TL["Timeline (Auto-checked, Labelled)"]
    P4 -->|Any Gate Fails or Photo/Abnormal| RQ["Keyboard-First Review Queue (Highlighted Crop)"]
    RQ -->|Verified + Highlighted + Dated| DB["Printable Doctor Brief (Verified Only)"]
    P4 -.-> AUD["Hash-Chained Audit Log (HMAC Fingerprints + Anchor)"]
    RQ -.-> AUD
```

## AI-Assisted Development & Governance Docs

- **Process & verification:** [`AI_USAGE.md`](AI_USAGE.md) — tools/models used, human-vs-AI split, concrete AI defects caught and corrected, and programmatic guardrails.
- **Agent instruction files:** [`AGENTS.md`](AGENTS.md), [`CLAUDE.md`](CLAUDE.md), [`GEMINI.md`](GEMINI.md), [`CONTEXT.md`](CONTEXT.md), and [`.claudeignore`](.claudeignore).
- **Assistant configs, memory & MCP:** [`.claude/`](.claude/) (settings, active project memory, skills/plugins, MCP notes) and [`.agents/`](.agents/) (global rules, sanitized MCP manifest).
- **Key-build session exports:** [`docs/ai-sessions/`](docs/ai-sessions/README.md) — verbatim prompts and debugging/review sessions for architecture reviews, tricky bugs, vocabulary refactor, and final safety + fresh-clone fixes.
- **CI guardrails:** [`.github/workflows/ci.yml`](.github/workflows/ci.yml) — backend vocabulary/OpenAPI/unit/demo-pack checks and frontend Vitest/typecheck/build on every push.

**What is built:**
- **Intake:** web upload and WhatsApp (a signed webhook, tested with a local simulator of Meta).
- **Approved sources only:** synthetic reports with a test code, and privacy-checked public-dataset images.
- **Pipeline:** pages, then words (the PDF's own text or OCR), then a model read (Gemini) with grounding and one
  bounded retry, then a table read, normalisation and the gates.
- **Values:** auto-checked only on a trusted layout with every gate passed; everything else goes to the review queue.
- **Reports:** formed from pages by their header; the patient is chosen from the header when it is unambiguous;
  resent reports are not shown twice; amendments are reviewed; "same report?" is asked when unsure.
- **Screens:** Inbox, keyboard-first Review with the highlighted crop, per-patient Timeline, and a printable
  Doctor brief of verified values only.
- **Records:** a hash-chained audit log, a per-document trace, an evaluation with fault injection, demo mode
  and resilience demos, Docker Compose.

## Dev setup (Windows)

PaddleOCR's dependencies hit Windows' 260-character path limit when the virtualenv sits deep in a long folder.
Keep the venv at a short path (every `uv` command below assumes this variable is set):

```powershell
$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\careledger"
uv sync
uv run playwright install chromium
```

Copy `.env.example` to `.env` and fill it in: `GEMINI_API_KEY`, `HF_TOKEN` (for the EkaCare datasets),
`DATABASE_URL=devdb`, and random values for `QR_SECRET` (64 hex chars), `SESSION_SECRET` and `SEED_PASSWORD`.

## Run it

```powershell
uv run python -m careledger.devdb start                          # local Postgres 16 (pgserver), no Docker needed
uv run python -m careledger.generator.cli --n 10 --seed 1        # synthetic reports + ground truth in var/synthetic
uv run python -m careledger.api                                  # migrates, seeds users, serves http://127.0.0.1:8000
uv run python -m careledger.runner.worker                        # processes queued steps
```

Log in as `Viplav` or `Sibling` with `SEED_PASSWORD`, then `POST /api/documents` (multipart `file`).
Only approved sources are accepted: synthetic reports (a test code on every page) and EkaCare validation-set
images whose privacy check is recorded in `data/eka_manifest.json`:

```powershell
uv run python -m careledger.data.ekacare fetch --limit 20       # images into git-ignored data/raw/eka
uv run python -m careledger.data.ekacare mark eka_007.png "what you checked"
```

## Web UI

```powershell
cd ui; npm install; npm run build; cd ..       # FastAPI then serves ui/dist at http://127.0.0.1:8000
uv run python -m careledger.devseed --n 3      # demo data through the real pipeline (no Gemini calls)
uv run python -m careledger.devseed --trusted-demo   # 3 verified reports (layout trusted) + a 4th with auto-checked values
uv run python -m careledger.devseed --grouping-demo  # a resent report, an amended one, and one sent as two files
```

For UI development, run `npm run dev` in `ui/` (Vite proxies `/api` to the API on :8000). After changing the API:
`uv run python -m careledger.api.openapi_export` then `npm run gen:api` (a test fails if you forget).

| Inbox (Source Guard at Intake) | Keyboard-First Review (Highlighted Crop) |
|---|---|
| ![Inbox screen](docs/img/inbox.png) | ![Review screen](docs/img/review.png) |

| Per-Patient Timeline | Printable Doctor Brief (Verified Only) |
|---|---|
| ![Timeline screen](docs/img/timeline.png) | ![Doctor brief](docs/img/brief.png) |

## Results

Full tables, every critical error and every escaped fault: [`eval/RESULTS.md`](eval/RESULTS.md) (regenerate with
`uv run python -m careledger.eval`; needs a Gemini key). Model: gemini-3.5-flash-lite, free tier.

Other models can read the pages too: any OpenAI-compatible endpoint (NVIDIA NIM, OpenRouter, Mistral), chosen with
`LLM_PROVIDER` and `LLM_MODEL` in `.env`. To compare models on the same pages, put each provider's key in `.env` and run
`uv run python -m careledger.eval --models gemini:gemini-3.5-flash-lite,gemini:gemma-4-31b-it`; the table goes to
`eval/MODELS.md` ([decision 076](docs/decisions/README.md)).

The safety number that matters is values nobody looked at (auto-checked):

| Slice | What | Auto-checked | Wrong among them |
|---|---|---|---|
| A | 24 synthetic reports, the two layouts built against | 111 values (39 %) on 18 reports | 0 (≤ 17 % of reports, 95 %) |
| B | 12 reports in 3 layouts written after the table read was frozen | none: the table read never agreed, so all went to review | — |
| C | 31 real Indian lab images (EkaCare), labelled by an AI, not a person | none: photos and new layouts are never auto-checked | — |

The model read on its own: F1 100 % / 86 % / 93 % on A / B / C. Two runs of the same 10 pages with the cache off
changed 0 of 115 values.

**What review let through.** The simulated caregiver knows the truth, so a wrong value after review means the
product let it be verified, not that a person misjudged. On A and B, 0. On C (in the 2026-12-19 run), **43 values on 6
real images were verified with no collection date**: the page prints one, the model read did not find it, and nothing
stopped the values being verified without it. That gap is now fixed in code ([decision 077](docs/decisions/README.md)):
verifying an undated or ungrounded-date report asks the caregiver for the date once per report, and the doctor brief
refuses undated values (as well as values with no highlighted spot, [decision 078](docs/decisions/README.md)).
`eval/RESULTS.md` keeps the verbatim 2026-12-19 live run rather than hand-editing results.

**Fault injection.** 20 faults planted on a trusted layout (swapped rows, a model misreading a number, a moved
decimal point, a wrong digit in the page's own words): **20 caught, 0 escaped**. In step 4, 4 of the 15 faults in
the page's words escaped, because both reads saw them; the read from the page's pixels
([decision 062](docs/decisions/README.md)) now catches them.

**Choosing the model.** Only Gemini 3.5 Flash-Lite completed the comparison sample on the day it ran
([`eval/MODELS.md`](eval/MODELS.md)). Gemma 4 31B on the same Gemini key answered "high demand" to 13 of 16 calls;
NVIDIA NIM's vision models refused every image ("content safety screening is temporarily unavailable"); OpenRouter's
free vision models were rate-limited upstream; Mistral's free plan refused the key. So the choice of Flash-Lite
rests on it being the only free model that finished, not on beating the others
([decision 039](docs/decisions/README.md)).

**Grouping (step 5, measured with a ground-truth model read, no quota).** 25 of 25 cases handled: two reports in
one PDF split, resent reports linked and not shown twice, amendments linked, reports sent as two files asked about,
unknown names left to a caregiver. 40 patients chosen from the header, **0 wrong**, 5 left to a caregiver. The
independent review of step 5 found ways a misread name could reach the wrong patient and ways a resent report could
hide a value. All are fixed with tests (decisions [063](docs/decisions/README.md) and [065](docs/decisions/README.md)).

**The first run caught a real bug.** On photos, the app showed OCR's garbled unit ("7p/6" for g/dL) on verified
values. Now a caregiver must choose a disputed unit ([decision 061](docs/decisions/README.md)). The independent
review then found the first fault run tested only 1 of 20 faults. Both are in the decision log. Limitations are
listed at the end of `eval/RESULTS.md`.

## WhatsApp (simulated)

```powershell
uv run python -m careledger.whatsapp phones add +919800000001 Mum      # a family phone
uv run python -m careledger.whatsapp.simulator send report.pdf --from 919800000001
```

The webhook is built to Meta's documentation: it accepts only bodies signed with the app secret
(`X-Hub-Signature-256`) and at most 1 MB, answers the verification challenge, drops messages from phones that are not family phones
(keeping only a hash of their number and the message id, no content), and is idempotent on Meta's message id. The worker then
runs each file through the same intake as a web upload, with the same size limit, and replies in one line.
**Media download and the replies are simulated**: the simulator stores media and signs webhooks as Meta documents
it. The webhook has never been called by Meta itself. Downloading media from the Graph API and sending replies
through it are the stretch goal and are **not built** ([decision 069](docs/decisions/README.md)).

## Demo mode and resilience demos

```powershell
uv run python -m careledger.demo load          # the demo set with Gemini's recorded answers (no key; needs the pack, below)
uv run python -m careledger.demo kill-worker   # a worker process killed mid-step; another resumes after its lease
uv run python -m careledger.demo quota         # a 429 reschedules the step without spending an attempt (simulated)
uv run python -m careledger.demo misaligned    # the model cites the next row's number; grounding catches it
uv run python -m careledger.demo resent        # the same report sent twice is linked and not shown twice
```

Demo mode (`CARELEDGER_DEMO=1` for the
worker) replays Gemini's recorded model reads from `demo/pack.jsonl`, keyed by the page's pixels, for the ten committed
synthetic files in `demo/files/` (nine PDFs and one photo), which are approved by their exact bytes (`demo/files.sha256`), so they work
under any `QR_SECRET`. A page not in the pack is dead-lettered,
never sent to Gemini ([decision 067](docs/decisions/README.md)). `python -m careledger.demo record` makes the
pack once, with a key. The resilience demos take the model read from the generator's ground truth; the runner, gates and
database are the real ones.

## Run it with Docker

```powershell
docker compose up --build        # postgres:16, migrate, api (http://127.0.0.1:8000), worker
```

**Fresh-clone check (2026-12-20):** cloned into an empty folder with `CARELEDGER_DEMO=1` and no `GEMINI_API_KEY`.
`docker compose up --build` built the image, started all four services, served the UI, refused unauthenticated API
calls, replayed `demo/files/basic_1.pdf` and `demo/files/photo.png` from `demo/pack.jsonl` to highlighted review cards,
and passed `python -m careledger.audit verify` (`anchor_ok=True`). Native `python -m careledger.demo load` on the same
fresh clone loaded all 10 demo files with no key (`anchor_ok=True`). (Earlier live-Gemini run on 2026-12-18:
[decision 068](docs/decisions/README.md); fresh-clone fix: [decision 078](docs/decisions/README.md).)

## Tests

```powershell
uv run pytest -q                  # add -m "not slow" to skip real OCR and the browser tests
cd ui; npm test; npm run typecheck
```

Tests start their own embedded Postgres under `%USERPROFILE%\.careledger-pgtest` (first run takes ~30 s).

## Licences

Code: MIT ([`LICENSE`](LICENSE)). The `data/` folder: CC BY-SA 4.0 ([`data/LICENSE`](data/LICENSE)).
Dependency licences: [`docs/spikes/licences.md`](docs/spikes/licences.md).
