"""Resilience you can demo (design §2 goal 8, §8; decision 067). Each scenario runs the real pipeline on a fresh
synthetic report and returns what happened, with a `story` of plain lines for the video:

- kill_worker: a real worker process is killed mid-step; after its lease expires another worker resumes the step;
  the killed worker's lease token can no longer commit (fencing).
- quota_wait: a per-minute 429 (simulated, and said so) reschedules the step without spending an attempt.
- misaligned: the model cites the next row's number; grounding catches it and the value goes to review.
- resent: the same report sent again is linked to the first and its values are not shown twice.

Model read comes from the generator's ground truth (no Gemini, no quota) unless stated; the pipeline, the runner, the
gates and the database are the real ones.
"""
from __future__ import annotations

import dataclasses
import os
import random
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from careledger.data import load_lab_tests
from careledger.devseed import GroundTruthClient
from careledger.generator import PATIENTS, ground_truth, make_report, render_pdf
from careledger.intake import ingest
from careledger.llm.gemini import RateLimited
from careledger.pipeline.extract import handle_extract
from careledger.pipeline.pages import handle_pages
from careledger.pipeline.words import handle_words
from careledger.route import handle_route
from careledger.runner.queue import Claim, complete
from careledger.runner.worker import run_once
from careledger.sources.guard import SourceGuard


def _report(seed: int, n: int = 8):
    return make_report(random.Random(seed), load_lab_tests(), "basic", PATIENTS[seed % 2], n_rows=n)


def _upload(engine, settings, spec, name: str):
    pdf = render_pdf(spec, settings.data_dir / "demo" / f"{name}.pdf", settings.qr_secret).read_bytes()
    return ingest(engine, settings, SourceGuard(settings.qr_secret, {}), data=pdf, filename=f"{name}.pdf",
                  mime="application/pdf", channel="demo", channel_message_id=None, family_phone=None,
                  user_id=None).document_id


def _handlers(settings, client):
    return {"pages": lambda e, c: handle_pages(e, c, data_dir=settings.data_dir),
            "words": lambda e, c: handle_words(e, c, data_dir=settings.data_dir),
            "extract": lambda e, c: handle_extract(e, c, data_dir=settings.data_dir, client_factory=lambda _e: client),
            "route": lambda e, c: handle_route(e, c, data_dir=settings.data_dir)}


def _drain(engine, handlers, doc, *, now=None, anchor=None) -> None:
    while run_once(engine, "demo", handlers=handlers, now=now, document_id=doc, anchor=anchor):  # only this demo's own steps
        pass


def _step(engine, doc, step):
    with engine.connect() as c:
        return c.execute(text("SELECT * FROM steps WHERE document_id = :d AND step = :s"), {"d": doc, "s": step}).one()


def _attempts(engine, step_id) -> list[dict]:
    with engine.connect() as c:
        rows = c.execute(text("SELECT attempt, worker, outcome, error FROM step_attempts WHERE step_id = :s "
                              "ORDER BY attempt"), {"s": step_id}).all()
    return [dict(r._mapping) for r in rows]


def kill_worker(engine, settings, *, database_url: str, lease_seconds: int = 5) -> dict:
    from careledger.runner.queue import claim

    spec = _report(601)
    doc = _upload(engine, settings, spec, "kill")
    truths = {doc: ground_truth(spec)}
    handlers = _handlers(settings, GroundTruthClient(engine, truths))
    run_once(engine, "demo", handlers=handlers, document_id=doc)  # 'pages'
    # The child works this document only: it can never pick up (or spend quota on) anything else in the database.
    env = dict(os.environ, DATABASE_URL=database_url, CARELEDGER_LEASE_SECONDS=str(lease_seconds),
               CARELEDGER_DATA_DIR=str(settings.data_dir), CARELEDGER_DEMO_SLOW_STEP="words",
               CARELEDGER_DEMO_SLOW_S="120", CARELEDGER_ONLY_DOCUMENT=str(doc), CARELEDGER_DEMO="1",
               GEMINI_API_KEY="")
    proc = subprocess.Popen([sys.executable, "-m", "careledger.runner.worker"], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.time() + 60
        while _step(engine, doc, "words").status != "running":
            if time.time() > deadline:
                raise RuntimeError("the worker never claimed the step")
            time.sleep(0.2)
        # The worker names itself host:pid. On Windows a venv's python.exe is a launcher that starts the real
        # interpreter as a child, so kill the process that actually holds the lease, then the launcher.
        with engine.connect() as c:
            holder = c.execute(text("SELECT worker FROM step_attempts WHERE step_id = :s AND ended_at IS NULL"),
                               {"s": _step(engine, doc, "words").id}).scalar()
        worker_pid = int(holder.rsplit(":", 1)[1])
        os.kill(worker_pid, signal.SIGTERM)  # TerminateProcess on Windows: no clean-up, no goodbye
    finally:
        proc.kill()
        proc.wait()
    killed_at = datetime.now(UTC)
    held = _step(engine, doc, "words")  # read after the kill: no heartbeat can move the lease any more
    time.sleep(max(0.0, (held.lease_until - datetime.now(UTC)).total_seconds()) + 0.5)
    taken = claim(engine, "demo", document_id=doc)  # the lease expired: another worker takes the step over
    zombie = Claim(held.id, doc, "words", held.attempts, held.lease_token)
    rejected = complete(engine, zombie) is False  # the killed worker's token, while the new holder is working
    handlers["words"](engine, taken)
    complete(engine, taken)
    _drain(engine, handlers, doc)
    attempts = _attempts(engine, held.id)
    with engine.connect() as c:
        report_values = c.execute(text("SELECT count(*) FROM report_values f JOIN reports r ON r.id = f.report_id "
                               "WHERE r.document_id = :d"), {"d": doc}).scalar()
    return {"document_id": str(doc), "step": "words", "killed_pid": worker_pid, "attempts": attempts,
            "zombie_commit_rejected": rejected, "report_values": report_values,
            "story": [f"Worker process {worker_pid} claimed 'words' for document {doc} with a {lease_seconds} s lease.",
                      f"Killed it at {killed_at:%H:%M:%S} UTC, mid-step.",
                      (f"Its lease ran out at {held.lease_until:%H:%M:%S}; worker '{attempts[-1]['worker']}' "
                      f"took the step over and finished it (attempt {attempts[-1]['attempt']})."),
                      ("While the new worker held the step, the killed worker's lease token tried to commit: "
                       f"{'rejected (fenced)' if rejected else 'ACCEPTED (bug)'}."),
                      f"The document went on to {report_values} extracted values. Trace: /documents/{doc}/trace"]}


class _QuotaOnce:
    """The first call gets a per-minute 429 (simulated); later calls answer from the ground truth."""

    def __init__(self, inner):
        self.inner, self.raised = inner, False

    def generate_json(self, **kw):
        if not self.raised:
            self.raised = True
            raise RateLimited(timedelta(seconds=37), per_day=False, message="simulated per-minute quota")
        return self.inner.generate_json(**kw)


def quota_wait(engine, settings) -> dict:
    spec = _report(602)
    doc = _upload(engine, settings, spec, "quota")
    handlers = _handlers(settings, _QuotaOnce(GroundTruthClient(engine, {doc: ground_truth(spec)})))
    _drain(engine, handlers, doc)  # pages, words, then extract is deferred
    waiting = _step(engine, doc, "extract")
    deferred_for = (waiting.run_after - datetime.now(UTC)).total_seconds()
    _drain(engine, handlers, doc, now=waiting.run_after + timedelta(seconds=1))
    with engine.connect() as c:
        status = c.execute(text("SELECT status FROM documents WHERE id = :d"), {"d": doc}).scalar()
        report_values = c.execute(text("SELECT count(*) FROM report_values f JOIN reports r ON r.id = f.report_id "
                               "WHERE r.document_id = :d"), {"d": doc}).scalar()
    return {"document_id": str(doc), "deferred_for_s": round(deferred_for), "attempts_after_deferral": waiting.attempts,
            "final_status": status, "report_values": report_values,
            "story": [f"Gemini answered 429 (per-minute quota; simulated for this demo) for document {doc}.",
                      (f"The extract step was rescheduled {round(deferred_for)} s later; attempts used: "
                      f"{waiting.attempts} (a quota wait is not a failure)."),
                      (f"When it ran again it finished: document {status}, {report_values} values. "
                      f"Trace: /documents/{doc}/trace")]}


class _Misaligned:
    """Model read cites the NEXT row's value word and number for the first row: the classic table misread."""

    def __init__(self, inner):
        self.inner = inner

    def generate_json(self, **kw):
        answer = self.inner.generate_json(**kw)
        rows = answer["rows"]
        if len(rows) > 1:
            rows[0] = {**rows[0], "value_raw": rows[1]["value_raw"], "value_ids": rows[1]["value_ids"]}
        return answer


def misaligned(engine, settings) -> dict:
    spec = _report(603)
    doc = _upload(engine, settings, spec, "misaligned")
    truth = ground_truth(spec)
    _drain(engine, _handlers(settings, _Misaligned(GroundTruthClient(engine, {doc: truth}))), doc)
    with engine.connect() as c:
        report_value = c.execute(text("SELECT f.* FROM report_values f JOIN reports r ON r.id = f.report_id WHERE r.document_id = :d "
                              "ORDER BY f.page_id, f.row_index LIMIT 1"), {"d": doc}).one()
    first = truth["rows"][0]
    reasons = (report_value.gates.get("grounded") or {}).get("reasons") or []
    return {"document_id": str(doc), "label": first["label"], "printed": first["value_text"],
            "claimed": report_value.value_raw, "status": report_value.status, "reasons": reasons,
            "story": [f"The page prints {first['label']} = {first['value_text']}.",
                      f"The model (simulated misread) claimed {report_value.value_raw}, citing the next row's number.",
                      f"Grounding: {', '.join(reasons) or 'passed'} -> {report_value.status}; one bounded retry did not fix it.",
                      f"It waits for a person with the crop highlighted. Trace: /documents/{doc}/trace"]}


def resent(engine, settings) -> dict:
    spec = _report(604)
    truths: dict = {}
    handlers = _handlers(settings, GroundTruthClient(engine, truths))
    first = _upload(engine, settings, spec, "dup1")
    truths[first] = ground_truth(spec)
    _drain(engine, handlers, first)
    again = dataclasses.replace(spec, layout="dense")  # same report, different file
    second = _upload(engine, settings, again, "dup2")
    truths[second] = ground_truth(again)
    _drain(engine, handlers, second)
    with engine.connect() as c:
        orig = c.execute(text("SELECT id FROM reports WHERE document_id = :d"), {"d": first}).scalar()
        dup = c.execute(text("SELECT id, resent_of FROM reports WHERE document_id = :d"), {"d": second}).one()
        counts = c.execute(text("SELECT count(*), count(*) FILTER (WHERE status = 'already_shown') FROM report_values "
                                "WHERE report_id = :r"), {"r": dup.id}).one()
    return {"original_report": orig, "resent_of": dup.resent_of, "values": counts[0], "already_shown": counts[1],
            "story": [f"The same report arrived twice, as two different files ({first} and {second}).",
                      (f"Same lab, date, patient and all {counts[0]} values: the second is linked to the first and its "
                      f"{counts[1]} values are not shown again. The Inbox says so.")]}
