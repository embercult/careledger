# CareLedger

Bounded AI for parents' scattered medical reports: the model proposes, code checks, a human approves.
Design, decisions and reviews: see [`docs/`](docs/) — start with [`docs/specs/2026-12-17-careledger-design.md`](docs/specs/2026-12-17-careledger-design.md).

## Dev setup (Windows)
PaddleOCR's dependencies hit Windows' 260-character path limit when the virtualenv sits deep in a long folder. Keep the venv at a short path:

```powershell
$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\careledger"
uv sync --extra paddle
uv run playwright install chromium
```
