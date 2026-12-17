# CareLedger

Bounded AI for parents' scattered medical reports: the model proposes, code checks, a human approves.
Design, decisions and reviews: see [`docs/`](docs/) — start with [`docs/specs/2026-12-17-careledger-design.md`](docs/specs/2026-12-17-careledger-design.md).

**Status:** steps 0–3 are built (step 3: read B, LOINC normalisation, validators, routing through every gate, revocable layout trust, per-document trace): upload → pages → words (text layer or OCR) → Gemini read A → grounding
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

## Tests

```powershell
uv run pytest -q                  # add -m "not slow" to skip real OCR and the browser test
cd ui; npm test; npm run typecheck
```

Tests start their own embedded Postgres under `%USERPROFILE%\.careledger-pgtest` (first run takes ~30 s).

## Licences

Code: MIT ([`LICENSE`](LICENSE)). The `data/` folder: CC BY-SA 4.0 ([`data/LICENSE`](data/LICENSE)).
Dependency licences: [`docs/spikes/licences.md`](docs/spikes/licences.md).
