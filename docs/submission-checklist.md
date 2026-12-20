# Submission checklist (Build at Damco, Engineer track)

## Code, Eval & Reproducibility
- [x] `eval/RESULTS.md` is from the final run (no `RESULTS.partial.md` left), and `README.md` quotes its numbers.
- [x] `demo/pack.jsonl` recorded (single model `gemini-3.5-flash-lite`), and `python -m careledger.demo load` works on a fresh clone with no key.
- [x] `docker compose up --build` works on a fresh clone (`CARELEDGER_DEMO=1`, no key, `audit verify` `anchor_ok=True`).
- [x] GitHub Actions CI configured (`.github/workflows/ci.yml`).

## Mandatory AI Development Deliverables
- [x] AI instruction & context files committed (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `CONTEXT.md`, `.claudeignore`).
- [x] Assistant config & extension folders committed (`.claude/`, `.agents/` — settings, active memory, skills/plugins, rules).
- [x] MCP server integrations documented (`.claude/mcp-integrations.md`, `.agents/mcp-servers.json`).
- [x] Prompt / session exports for key parts of the build committed (`docs/ai-sessions/`).
- [x] `AI_USAGE.md` committed at repository root.
- [x] Real, un-squashed commit history preserved on `main`, with AI `Co-Authored-By:` trailers on new commits.

## Final Steps (Owner)
- [x] `main` pushed to https://github.com/embercult/careledger, CI green, and `README.md` renders cleanly on GitHub.
- [x] Video recorded (12–15 minutes: Problem Framing 2–3m, System Design 5–6m, Tradeoffs 3–4m, Failure Modes 2m).
- [x] Video uploaded (unlisted is fine) and its link added to `README.md` (https://youtu.be/Tke4om8Jcl8).
- [ ] Email sent to the hiring address from the challenge page: repo URL, video link, and two lines on the problem.
- [ ] Expect next: code review (about 5 business days), a 20-minute discussion, a culture screen.
