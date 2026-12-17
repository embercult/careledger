"""The simulated reviewer (design §9 'simulated-review run'): acts only on what the review queue shows it.

For each open review item of a report: chooses the true parent; for a fact, finds the ground-truth row it
stands for (by analyte, else by label) — verifies it if the value matches the page, corrects it to the printed
value if not, rejects it if no such row exists; closes page items. It never touches auto-accepted facts:
those are exactly what the evaluation measures.
"""
from __future__ import annotations

import datetime as _dt

from sqlalchemy import select

from careledger import review, schema
from careledger.eval.metrics import norm_label, same_value


def match_truth(fact, truth_rows: list[dict]) -> dict | None:
    if fact.analyte_key:
        same = [t for t in truth_rows if t.get("analyte_key") == fact.analyte_key]
        if same:
            return same[0]
    label = norm_label(fact.label_text or fact.label_raw)
    same = [t for t in truth_rows if norm_label(t["label"]) == label]
    if len(same) > 1:
        same = [t for t in same if same_value(t["value"], fact.value_raw)] or same
    if same:
        return same[0]
    by_value = [t for t in truth_rows if same_value(t["value"], fact.value_raw)]
    return by_value[0] if len(by_value) == 1 else None


def choose_patient(engine, report_id, patient_id: int, user_id: int) -> None:
    """The parent question comes first; answering it re-routes the report (the patient gate)."""
    review.assign_patient(engine, report_id, patient_id, user_id)


def review_report(engine, report_id, truth_rows: list[dict], patient_id: int, user_id: int) -> None:
    for _ in range(500):
        with engine.connect() as c:
            item = c.execute(select(schema.review_items).where(schema.review_items.c.report_id == report_id,
                                                               schema.review_items.c.resolved_at.is_(None))
                             .order_by(schema.review_items.c.id).limit(1)).first()
            fact = c.execute(select(schema.facts).where(schema.facts.c.id == item.fact_id)).first() if item and item.fact_id else None
        if item is None:
            return
        if item.kind == "patient":
            review.assign_patient(engine, report_id, patient_id, user_id)
            continue
        if item.kind == "page":
            review.dismiss(engine, item.id, user_id, reason="page_reviewed_manually")
            continue
        if fact is None or fact.status not in ("needs_review", "extracted"):
            with engine.begin() as c:  # stale item (fact already decided)
                c.execute(schema.review_items.update().where(schema.review_items.c.id == item.id)
                          .values(resolved_by=user_id, resolved_at=_dt.datetime.now(_dt.timezone.utc)))
            continue
        truth = match_truth(fact, truth_rows)
        if truth is None:
            review.reject(engine, fact.id, user_id, version=fact.version, reason="Not a test result")
        elif same_value(truth["value"], fact.value_raw):
            review.verify(engine, fact.id, user_id, version=fact.version)
        else:
            review.verify(engine, fact.id, user_id, version=fact.version, value=truth["value"])
    raise RuntimeError(f"review of report {report_id} did not converge")
