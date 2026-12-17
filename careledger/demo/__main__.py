"""python -m careledger.demo <command>

  kill-worker | quota | misaligned | duplicate   a resilience demo on the dev database, told as a short story
  record                                         run the demo set through real Gemini once; writes demo/pack.jsonl
  load                                           run the demo set from demo/pack.jsonl (no key, no quota)
"""
from __future__ import annotations

import argparse
import os
from dataclasses import replace
from pathlib import Path

from careledger.db import make_engine, migrate
from careledger.settings import load_settings
from careledger.users import seed_users

PACK = Path("demo/pack.jsonl")
FILES = Path("demo/files")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m careledger.demo")
    ap.add_argument("command", choices=["kill-worker", "quota", "misaligned", "duplicate", "record", "load"])
    args = ap.parse_args(argv)
    settings = load_settings()
    from careledger.devseed import _local

    if not _local(settings.database_url):
        raise SystemExit("the demos only run against a local database")
    migrate(settings.database_url)
    engine = make_engine(settings.database_url)
    seed_users(engine, settings.seed_password)
    from careledger.demo import pack, scenarios

    if args.command == "record":
        from careledger.eval.__main__ import _fresh_db
        from careledger.llm.gemini import GeminiClient

        url = _fresh_db(settings.database_url, "careledger_demo_record")
        rec_engine = make_engine(url)
        PACK.parent.mkdir(exist_ok=True)
        PACK.write_text("")
        key, model = os.environ["GEMINI_API_KEY"], os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite"
        docs = pack.record(rec_engine, replace(settings, database_url=url, data_dir=Path("var/demo-record")),
                           pack.demo_files(FILES, settings.qr_secret), PACK,
                           client_factory=lambda e, truths: GeminiClient(e, model=model, api_key=key))
        print(f"recorded {sum(1 for _ in PACK.open(encoding='utf-8'))} answers for {len(docs)} files into {PACK}")
        return
    if args.command == "load":
        from careledger.demo.replay import ReplayClient

        model = os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite"
        docs = pack.load(engine, settings, pack.demo_files(FILES, settings.qr_secret),
                         client=ReplayClient(engine, PACK, model=model))
        print(f"loaded {len(docs)} demo files with Gemini's recorded answers; open http://127.0.0.1:8000/review")
        return
    run = {"kill-worker": lambda: scenarios.kill_worker(engine, settings, database_url=settings.database_url),
           "quota": lambda: scenarios.quota_wait(engine, settings),
           "misaligned": lambda: scenarios.misaligned(engine, settings),
           "duplicate": lambda: scenarios.duplicate(engine, settings)}[args.command]
    for line in run()["story"]:
        print(line)


if __name__ == "__main__":
    main()
