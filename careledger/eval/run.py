"""Run one slice through the real pipeline, then the simulated caregiver, and score every value."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text

from careledger import schema
from careledger.eval.cases import Case
from careledger.eval.metrics import SHOWN, DocOutcome, ValueOutcome, range_error, same_unit, same_value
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

CAREGIVER = "Evaluator"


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
            # A quota wait's reason is on the step (and on its latest attempt).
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


def _score(engine, document_id, case: Case, routed: dict, wrong_patient: set = frozenset()) -> list[ValueOutcome]:
    with engine.connect() as c:
        report_values = c.execute(select(schema.report_values, schema.pages.c.word_source,
                                         schema.reports.c.collection_date)
                          .join(schema.reports, schema.report_values.c.report_id == schema.reports.c.id)
                          .join(schema.pages, schema.report_values.c.page_id == schema.pages.c.id)
                          .where(schema.reports.c.document_id == document_id)).all()
    return score_values(report_values, case.truth_rows, routed, doc_id=str(document_id), wrong_patient=wrong_patient,
                        truth_date=case.collection_date)


def _judge(row, truth_rows: list[dict], truth_date=None) -> tuple[bool, str]:
    """Is this row, as a user would see it, wrong? (critical, why)"""
    t = match_truth(row, truth_rows)
    if t is None:
        return True, "shown but not a row on the page"
    shown_date = getattr(row, "collection_date", None)
    if truth_date is not None and shown_date != truth_date:
        return True, f"collection date {shown_date} vs truth {truth_date}"
    if not same_value(t["value"], row.value_raw):
        return True, f"value {row.value_raw} vs truth {t['value']}"
    if t.get("lab_test_key") and row.lab_test_key and row.lab_test_key != t["lab_test_key"]:
        return True, f"lab_test {row.lab_test_key} vs {t['lab_test_key']}"
    shown_unit = row.unit_text or row.unit_raw
    if t.get("unit") and shown_unit and not same_unit(shown_unit, t["unit"]):
        return True, f"unit {shown_unit} vs truth {t['unit']}"
    return False, ""


def score_values(report_values, truth_rows: list[dict], routed: dict, *, doc_id: str, wrong_patient: set = frozenset(),
                 truth_date=None) -> list[ValueOutcome]:
    """`routed`: value id -> the row as routing left it, before the simulated caregiver acted. An auto-checked value
    is judged on that snapshot: a later correction (after a revocation) does not undo what a user saw meanwhile."""
    out = []
    for f in report_values:
        if f.replaces is not None:
            continue  # scored through the original row below
        final = next((x for x in report_values if x.replaces == f.id), f)
        snap = routed.get(f.id)
        routed_status = snap.status if snap is not None else f.status
        truth = match_truth(f, truth_rows)
        value_ok = bool(truth) and same_value(truth["value"], f.value_raw)
        if routed_status == "auto_checked":
            seen = snap
            if getattr(seen, "collection_date", None) is None and getattr(f, "collection_date", None) is not None:
                seen = _with_date(seen, f.collection_date)  # the routed snapshot is a value row without its report
            shown, (critical, detail) = True, _judge(seen, truth_rows, truth_date)
        else:
            seen = final
            shown = final.status in SHOWN
            critical, detail = _judge(final, truth_rows, truth_date) if shown else (False, "")
        if shown and not critical and f.report_id in wrong_patient:
            critical, detail = True, "shown under the wrong patient"
        rng_err = bool(shown and truth and range_error(getattr(seen, "range_raw", None), getattr(seen, "flag_raw", None),
                                                       truth.get("range"), truth.get("flag"), value=seen.value_raw))
        gates = f.gates or {}
        out.append(ValueOutcome(doc_id, routed_status, final.status, truth is not None, value_ok, shown, critical,
                               (gates.get("table_read_agrees") or {}).get("result", "n/a"), f.word_source != "text_layer",
                               detail, next((i for i, t in enumerate(truth_rows) if t is truth), None), rng_err))
    return out


def _with_date(row, collection_date):
    from types import SimpleNamespace

    return SimpleNamespace(**{**row._asdict(), "collection_date": collection_date}) if hasattr(row, "_asdict") \
        else SimpleNamespace(**{**vars(row), "collection_date": collection_date})


def run_slice(engine, settings, cases: list[Case], *, client_factory, slice_name: str) -> list[DocOutcome]:
    seed_users(engine, "eval")
    with engine.begin() as c:
        c.execute(text("INSERT INTO users (name, password_hash) VALUES (:n, 'x') ON CONFLICT DO NOTHING"), {"n": CAREGIVER})
        user_id = c.execute(text("SELECT id FROM users WHERE name = :n"), {"n": CAREGIVER}).scalar_one()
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
        res = ingest(engine, settings, guard, data=case.data, filename=case.name, mime=case.mime, channel="eval",
                     channel_message_id=None, family_phone=None, user_id=None)
        if res.status != "received" or res.repeat_of is not None:
            raise IncompleteRun(f"{case.name}: intake {res.status} {res.reason or 'duplicate'}")
        truths[res.document_id] = case.truth
        client = client_factory(engine, truths)
        _drain(engine, handlers)
        with engine.connect() as c:  # step 5: a document may hold several reports
            report_ids = list(c.execute(select(schema.reports.c.id).where(
                schema.reports.c.document_id == res.document_id).order_by(schema.reports.c.created_at)).scalars())
        patient_id = patient_ids[case.patient_index % len(patient_ids)]
        for rid in report_ids:
            choose_patient(engine, rid, patient_id, user_id)  # first question (if asked); re-routes the report
        with engine.connect() as c:
            # Chosen from the header but not the case's patient: every value shown there is a critical error.
            wrong_patient = set(c.execute(select(schema.reports.c.id).where(
                schema.reports.c.id.in_(report_ids), schema.reports.c.patient_id != patient_id)).scalars()) \
                if report_ids else set()
            routed = {r.id: r for r in c.execute(select(schema.report_values).where(schema.report_values.c.report_id.in_(report_ids)))} \
                if report_ids else {}
            calls = c.execute(text("SELECT count(*), coalesce(sum(latency_s), 0) FROM llm_calls WHERE document_id = :d "
                                   "AND NOT cache_hit"), {"d": res.document_id}).one()
        for rid in report_ids:
            review_report(engine, rid, case.truth_rows, patient_id, user_id, collection_date=case.collection_date)
        outcomes.append(DocOutcome(case.name, slice_name, case.capture, len(case.truth_rows),
                                   _score(engine, res.document_id, case, routed, wrong_patient) if report_ids else [],
                                   int(calls[0]), float(calls[1])))
    return outcomes
