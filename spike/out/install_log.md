# Install log (spike, 2026-12-17)

- Host: Windows 11, Python 3.12.13 installed by `uv python install 3.12` (host has 3.11 only).
- `uv sync --extra paddle` succeeded: paddleocr 3.8.0, paddlepaddle 3.3.1 (CPU), paddlex 3.8.0, rapidocr 3.10.1, onnxruntime 1.32.0, pdfplumber 0.11.11, pypdfium2 5.15.2, google-genai 3.11.0.
- **Finding:** with the venv inside the project folder (path ≈ 204 chars), `import paddleocr` failed:
  `ImportError: DLL load failed while importing orchestrator: The filename or extension is too long.`
  (chardet's compiled module, pulled in by paddlex) — Windows MAX_PATH (260). All other imports worked.
- **Fix used:** venv at a short path via `UV_PROJECT_ENVIRONMENT=C:/Users/vipla/.venvs/careledger`. Then all imports OK.
- Alternatives not taken: enabling Windows long paths (system setting); moving the repo to a shorter path (author's call later).
- Consequence for the product: Docker (Linux) builds are unaffected; Windows dev setups need a short venv path — note in README.
