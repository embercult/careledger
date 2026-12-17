# CareLedger Step 6 — Resilience demos, demo mode, Docker Compose

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Anyone can run CareLedger and watch it handle failure, without a Gemini key and on any day.

The video's failure demos each run as one command that prints a short, true story with a link to the trace:
- a worker killed mid-step and resumed;
- quota-aware waiting;
- a misaligned value caught;
- a duplicate suppressed.

Demo mode replays real Gemini answers from a committed pack. Docker Compose starts the whole system.

**Architecture:**
- `careledger/demo/` holds `replay.py` and `scenarios.py`, with a `__main__` that runs `record`, `load` and the scenarios.
- **Replay pack.** A pack is a JSONL of real read-A answers keyed by page content: sha256 of the page image, page number, model, prompt hash and schema version. It deliberately leaves out the document id, so it replays into any database. Only synthetic documents go into the committed pack.
- **Demo mode.** `CARELEDGER_DEMO=1` makes the worker use `ReplayClient`. It never calls Gemini. A miss dead-letters the step with "not in the demo pack".
- **Docker.** A multi-stage Dockerfile: a UI build stage, then a Python runtime stage. Compose runs `postgres:16`, `migrate`, `api` and `worker`.

**Spec:** design §2 goal 8 ("resilience you can demo"), §5 (runtime: Docker Compose; demo mode replays from a warmed cache), §8 (failure modes), and §10 step 6 plus the video plan. Decisions 040 and 050.

## Global Constraints
- Only approved sources: the replay client still runs the source re-check before answering.
- The committed pack holds answers for synthetic documents only. No EkaCare-derived output is committed beyond the existing labels.
- No Gemini calls in tests. Recording the pack uses the free tier, once, after the quota resets.
- Docker files are written now but **cannot be verified on this machine until Docker Desktop's engine runs** (decision 011). This is stated in the README, and nothing claims they work until they are run.
- Commits carry no Claude attribution.

## Review Focus
1. **A replay miss never falls back to a live call** (no key, no quota): pinned by `test_replay_miss_dead_letters_with_a_clear_reason`.
2. **The killed-worker demo shows a real kill, not a simulation:** the child process is killed with SIGTERM/TerminateProcess mid-handler, and a second worker completes after the lease expires. Pinned by `test_kill_worker_scenario_resumes_after_lease`.
3. **The quota demo spends no attempts:** pinned by `test_quota_scenario_defers_without_spending_attempts`.

### Task 1: Replay pack and demo mode
- `careledger/demo/replay.py`:
  - `pack_key(page_no, image_png, prompt, model, schema_version) -> str`;
  - `record_pack(engine, out_path, document_ids)`, which exports from `llm_cache` and `pages`;
  - `class ReplayClient(engine, pack_path)` with the same `generate_json` signature as `GeminiClient`, running the source check, logging `llm_calls` with `cache_hit=True`, and raising `DemoMiss` on a miss.
- The handlers' `_gemini_client` returns `ReplayClient` when `CARELEDGER_DEMO=1`. The extract step turns `DemoMiss` into a dead letter.
- Tests:
  - `test_replay_hit_returns_the_recorded_answer`;
  - `test_replay_miss_dead_letters_with_a_clear_reason`;
  - `test_replay_still_refuses_unapproved_sources`;
  - `test_pack_key_ignores_document_id`.

### Task 2: Resilience scenarios
- `careledger/demo/scenarios.py`: `kill_worker(settings)`, `quota_wait(settings)`, `misaligned(settings)`, `duplicate(settings)`. Each returns a dict of facts and prints a narrated story; it is for the dev database only.
- `python -m careledger.demo <scenario>`.
- Tests: one per scenario, in the test database with fake clients.

### Task 3: Docker Compose
- `Dockerfile` (multi-stage), `.dockerignore`, `compose.yaml`: `postgres:16` with a health check, `migrate` (one-shot), `api` (uvicorn, serving `ui/dist`) and `worker` (`CARELEDGER_DEMO` passed through).
- The RapidOCR models are baked into the image.
- `test_compose_file_is_consistent`: services, depends_on and env var names match `settings.py`. This is a static check only.

### Task 4: Docs
README "Run it with Docker" and "Demo mode", decisions 067 (replay pack keyed by content) and 068 (Docker unverified until run), and showcase notes.
