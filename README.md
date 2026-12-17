# CareLedger

Bounded AI for parents' scattered medical reports: the model proposes, code checks, a human approves.
Design, decisions and reviews: see [`docs/`](docs/) — start with [`docs/specs/2026-12-17-careledger-design.md`](docs/specs/2026-12-17-careledger-design.md).

**Status:** steps 0–4 are built (step 4: the evaluation, below) (step 3: read B, LOINC normalisation, validators, routing through every gate, revocable layout trust, per-document trace): upload → pages → words (text layer or OCR) → Gemini read A → grounding
(one bounded retry) → facts for review, with a review / timeline / doctor-brief API and a hash-chained audit log.
Step 2b adds the web UI: Inbox, keyboard-first Review with the highlighted source crop, per-parent Timeline and a
printable Doctor brief of human-verified values. See [`docs/spikes/`](docs/spikes/) for findings and end-to-end runs.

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
Only approved sources are accepted: synthetic PDFs (signed QR on every page) and EkaCare validation-set images
whose residual-PII check is recorded in `data/eka_manifest.json`:

```powershell
uv run python -m careledger.data.ekacare fetch --limit 20       # images into git-ignored data/raw/eka
uv run python -m careledger.data.ekacare mark eka_007.png "what you checked"
```

## Web UI

```powershell
cd ui; npm install; npm run build; cd ..       # FastAPI then serves ui/dist at http://127.0.0.1:8000
uv run python -m careledger.devseed --n 3      # demo data through the real pipeline (no Gemini calls)
uv run python -m careledger.devseed --trusted-demo   # 3 verified reports (layout trusted) + a 4th with auto-checked values
```

For UI development, run `npm run dev` in `ui/` (Vite proxies `/api` to the API on :8000). After changing the API:
`uv run python -m careledger.api.openapi_export` then `npm run gen:api` (a test fails if you forget).

| Review | Doctor brief |
|---|---|
| ![Review screen](docs/img/review.png) | ![Doctor brief](docs/img/brief.png) |

## Results

Full tables, every critical error and every escaped fault: [`eval/RESULTS.md`](eval/RESULTS.md) (regenerate with
`uv run python -m careledger.eval`; needs a Gemini key). Model: gemini-3.5-flash-lite, free tier.

| Slice | What | Shown values | Critical errors among them | Auto-accepted |
|---|---|---|---|---|
| A | 24 synthetic reports, the two layouts built against | 282 | 0 (≤ 1.1 %) | 43 %, 0 errors |
| B | 12 reports in 3 layouts written after the parser was frozen | 154 | 0 (≤ 1.9 %) | none — read B never agreed, so all went to review |
| C | 31 real Indian lab images (EkaCare), labelled by an AI, not a person | 199 | 0 (≤ 1.5 %) | none — images never auto-accept |

Read A on its own: 100 % / 86 % / 93 % F1 on A / B / C. Fault injection: 20 of 20 corrupted values caught.
Where nothing auto-accepts, zero means nothing slipped past review. The first run found one way something did:
on photos the app showed OCR's garbled unit ("7p/6" for g/dL) on values people verified, now fixed
([decision 061](docs/decisions/README.md)). Limitations are listed at the end of RESULTS.md.

## Tests

```powershell
uv run pytest -q                  # add -m "not slow" to skip real OCR and the browser test
cd ui; npm test; npm run typecheck
```

Tests start their own embedded Postgres under `%USERPROFILE%\.careledger-pgtest` (first run takes ~30 s).

## Licences

Code: MIT ([`LICENSE`](LICENSE)). The `data/` folder: CC BY-SA 4.0 ([`data/LICENSE`](data/LICENSE)).
Dependency licences: [`docs/spikes/licences.md`](docs/spikes/licences.md).
