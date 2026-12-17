"""Run one slice through the real pipeline, then the simulated reviewer, and score every fact."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text

from careledger import schema
from careledger.eval.cases import Case
from careledger.eval.metrics import SHOWN, DocOutcome, FactOutcome, same_unit, same_value
from careledger.eval.review_sim import choose_patient, match_truth, review_report
from careledger.intake import ingest
from careledger.pipeline.extract import handle_extract
from careledger.pipeline.pages import handle_pages
from careledger.pipeline.words import handle_words
from careledger.route import handle_route
from careledger.runner.worker import run_once
from careledger.sources.guard import SourceGuard
from careledger.sources.manifest import load_manifest
from careledger.users import seed_users

REVIEWER = "Evaluator"


class IncompleteRun(Exception):
    """The slice could not finish (e.g. the free-tier daily quota ran out); no results are reported."""


TRANSIENT = ("Unavailable(", "TimedOut(")


def revive_transient(engine, budget: dict, *, limit: int = 3, pause_s: int = 300) -> int:
    """Give steps that died only of 'model busy' or timeouts another round after a pause (up to `limit`
    rounds per step). Real errors stay dead. Returns how many steps were revived."""
    revived = 0
    with engine.begin() as c:
        for sid, err in c.execute(text("SELECT id, coalesce(last_error, '') FROM steps WHERE status = 'dead'")).all():
            if not err.startswith(TRANSIENT) or budget.get(sid, 0) >= limit:
                continue
            budget[sid] = budget.get(sid, 0) + 1
            c.execute(text("UPDATE steps SET status = 'queued', attempts = 0, "
                           "run_after = now() + make_interval(secs => :p) WHERE id = :id"), {"id": sid, "p": pause_s})
            revived += 1
    return revived


def _drain(engine, handlers) -> None:
    budget: dict = {}
    while True:
        if run_once(engine, "eval", handlers=handlers):
            continue
        if revive_transient(engine, budget):
            continue
        with engine.connect() as c:
            # A deferral (quota) leaves last_error empty; its reason is on the step's latest attempt.
            waiting = c.execute(text("""SELECT s.step, s.run_after, COALESCE(s.last_error,
                    (SELECT a.error FROM step_attempts a WHERE a.step_id = s.id ORDER BY a.attempt DESC, a.ended_at DESC NULLS LAST LIMIT 1)) AS last_error
                FROM steps s WHERE s.status IN ('queued','running')""")).all()
            dead = c.execute(text("SELECT step, last_error FROM steps WHERE status = 'dead'")).all()
        if dead:
            raise IncompleteRun(f"step dead-lettered: {dead[0].step}: {dead[0].last_error}")
        if not waiting:
            return
        soonest = min(w.run_after for w in waiting)
        if soonest > datetime.now(timezone.utc) + timedelta(minutes=10):
            raise IncompleteRun(f"still waiting: next attempt at {soonest:%Y-%m-%d %H:%M} UTC after {waiting[0].last_error}")
        import time

        time.sleep(min(30.0, max(1.0, (soonest - datetime.now(timezone.utc)).total_seconds())))


def _score(engine, document_id, case: Case, routed: dict) -> list[FactOutcome]:
    out = []
    with engine.connect() as c:
        facts = c.execute(select(schema.facts, schema.pages.c.word_source)
                          .join(schema.reports, schema.facts.c.report_id == schema.reports.c.id)
                          .join(schema.pages, schema.facts.c.page_id == schema.pages.c.id)
                          .where(schema.reports.c.document_id == document_id)).all()
    for f in facts:
        if f.supersedes is not None:
            continue  # scored through the original row below
        final = f
        replacement = next((x for x in facts if x.supersedes == f.id), None)
        if replacement is not None:
            final = replacement
        truth = match_truth(f, case.truth_rows)
        value_ok = bool(truth) and same_value(truth["value"], f.value_raw)
        shown = final.status in SHOWN
        critical = False
        detail = ""
        if shown:
            t2 = match_truth(final, case.truth_rows)
            if t2 is None:
                critical, detail = True, "shown but not a row on the page"
            elif not same_value(t2["value"], final.value_raw):
                critical, detail = True, f"value {final.value_raw} vs truth {t2['value']}"
            elif t2.get("analyte_key") and final.analyte_key and final.analyte_key != t2["analyte_key"]:
                critical, detail = True, f"analyte {final.analyte_key} vs {t2['analyte_key']}"
            elif t2.get("unit") and (final.unit_text or final.unit_raw) and \
                    not same_unit(final.unit_text or final.unit_raw, t2["unit"]):
                critical, detail = True, f"unit {final.unit_text or final.unit_raw} vs truth {t2['unit']}"
        gates = f.gates or {}
        out.append(FactOutcome(str(document_id), routed.get(f.id, f.status), final.status, truth is not None, value_ok,
                               shown, critical, (gates.get("read_b_agrees") or {}).get("result", "n/a"),
                               f.word_source != "text_layer", detail,
                               next((i for i, t in enumerate(case.truth_rows) if t is truth), None)))
    return out


def run_slice(engine, settings, cases: list[Case], *, client_factory, slice_name: str) -> list[DocOutcome]:
    seed_users(engine, "eval")
    with engine.begin() as c:
        c.execute(text("INSERT INTO users (name, password_hash) VALUES (:n, 'x') ON CONFLICT DO NOTHING"), {"n": REVIEWER})
        user_id = c.execute(text("SELECT id FROM users WHERE name = :n"), {"n": REVIEWER}).scalar_one()
        patient_ids = [r[0] for r in c.execute(text("SELECT id FROM patients ORDER BY id"))]
    guard = SourceGuard(settings.qr_secret, load_manifest())
    truths: dict = {}
    client = None
    handlers = {
        "pages": lambda e, cl: handle_pages(e, cl, data_dir=settings.data_dir),
        "words": lambda e, cl: handle_words(e, cl, data_dir=settings.data_dir),
        "extract": lambda e, cl: handle_extract(e, cl, data_dir=settings.data_dir, client_factory=lambda _e: client),
        "route": lambda e, cl: handle_route(e, cl),
    }
    outcomes = []
    for case in cases:
        res = ingest(engine, settings, guard, data=case.data, filename=case.name, mime=case.mime, channel="upload",
                     channel_message_id=None, sender="eval", user_id=None)
        if res.status != "received" or res.duplicate_of is not None:
            raise IncompleteRun(f"{case.name}: intake {res.status} {res.reason or 'duplicate'}")
        truths[res.document_id] = case.truth
        client = client_factory(engine, truths)
        _drain(engine, handlers)
        with engine.connect() as c:
            report_id = c.execute(select(schema.reports.c.id).where(schema.reports.c.document_id == res.document_id)).scalar()
        patient_id = patient_ids[case.patient_index % len(patient_ids)]
        if report_id is not None:
            choose_patient(engine, report_id, patient_id, user_id)  # first question; re-routes the report
        with engine.connect() as c:
            routed = {r.id: r.status for r in c.execute(select(schema.facts.c.id, schema.facts.c.status)
                                                        .where(schema.facts.c.report_id == report_id))} if report_id else {}
            calls = c.execute(text("SELECT count(*), coalesce(sum(latency_s), 0) FROM llm_calls WHERE document_id = :d "
                                   "AND NOT cache_hit"), {"d": res.document_id}).one()
        if report_id is not None:
            review_report(engine, report_id, case.truth_rows, patient_id, user_id)
        outcomes.append(DocOutcome(case.name, slice_name, case.capture, len(case.truth_rows),
                                   _score(engine, res.document_id, case, routed) if report_id else [],
                                   int(calls[0]), float(calls[1])))
    return outcomes
