"""The simulated reviewer (design §9 'simulated-review run'): acts only on what the review queue shows it.

For each open review item of a report: chooses the true parent; for a fact, finds the ground-truth row it
stands for (by analyte, else by label) — verifies it if the value matches the page, corrects it to the printed
value if not, rejects it if no such row exists; closes page items. It never touches auto-accepted facts:
those are exactly what the evaluation measures.
"""
from __future__ import annotations

import datetime as _dt
import difflib

from sqlalchemy import select

from careledger import review, schema
from careledger.eval.metrics import norm_label, same_unit, same_value


def match_truth(fact, truth_rows: list[dict]) -> dict | None:
    if fact.analyte_key:
        same = [t for t in truth_rows if t.get("analyte_key") == fact.analyte_key]
        if same:  # a page may print one analyte twice (mg/dl and mmol/l): prefer the row with this value
            return next((t for t in same if same_value(t["value"], fact.value_raw)), same[0])
    label = norm_label(fact.label_text or fact.label_raw)
    same = [t for t in truth_rows if norm_label(t["label"]) == label]
    if len(same) > 1:
        same = [t for t in same if same_value(t["value"], fact.value_raw)] or same
    if same:
        return same[0]
    # Last resort: the only row with this value, and only if its name is close to what was read. A right number
    # under the wrong test name is an error a careful person would reject, not verify.
    by_value = [t for t in truth_rows if same_value(t["value"], fact.value_raw)]
    if len(by_value) == 1 and label_similarity(fact, by_value[0]["label"]) >= LABEL_SIMILAR:
        return by_value[0]
    return None


LABEL_SIMILAR = 0.6


def label_similarity(fact, truth_label: str) -> float:
    t = norm_label(truth_label)
    return max(difflib.SequenceMatcher(None, norm_label(x), t).ratio() for x in (fact.label_text, fact.label_raw) if x) \
        if (fact.label_text or fact.label_raw) else 0.0


def decide(fact, truth: dict | None, claimed: bool = False) -> tuple[str, str | None, str | None]:
    """What the reviewer does with one shown fact: ('verify'|'correct'|'reject'|'duplicate', new value, new unit).
    `claimed`: another fact of this report already stands for that row (e.g. the S.I.-unit line of a test the labels
    record once, or an older column of a cumulative table): a careful person rejects it as a duplicate."""
    if truth is None:
        return "reject", None, None
    if claimed:
        return "duplicate", None, None
    value = None if same_value(truth["value"], fact.value_raw) else truth["value"]
    shown_unit = fact.unit_text if fact.unit_text is not None else fact.unit_raw
    unit = truth["unit"] if truth.get("unit") and not same_unit(shown_unit, truth["unit"]) else None
    return ("verify", None, None) if value is None and unit is None else ("correct", value, unit)


def choose_patient(engine, report_id, patient_id: int, user_id: int) -> None:
    """The parent question comes first; answering it re-routes the report (the patient gate). Asked only if the
    parent was not already chosen from the report's header (step 5), as a person would only see it then."""
    with engine.connect() as c:
        chosen = c.execute(select(schema.reports.c.patient_id).where(schema.reports.c.id == report_id)).scalar()
    if chosen is None:
        review.assign_patient(engine, report_id, patient_id, user_id)


def review_report(engine, report_id, truth_rows: list[dict], patient_id: int, user_id: int) -> None:
    with engine.connect() as c:  # rows already stood for by auto-accepted facts count as claimed
        claimed = {id(t) for f in c.execute(select(schema.facts).where(schema.facts.c.report_id == report_id,
                                                                       schema.facts.c.status == "auto_accepted"))
                   if (t := match_truth(f, truth_rows)) is not None}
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
        action, value, unit = decide(fact, truth, claimed=truth is not None and id(truth) in claimed)
        if action == "reject":
            review.reject(engine, fact.id, user_id, version=fact.version, reason="Not a test result")
        elif action == "duplicate":
            review.reject(engine, fact.id, user_id, version=fact.version, reason="Duplicate row")
        else:
            claimed.add(id(truth))
            review.verify(engine, fact.id, user_id, version=fact.version, value=value, unit=unit)
    raise RuntimeError(f"review of report {report_id} did not converge")
