"""The simulated caregiver (design §9 'simulated-review run'): acts only on what the review queue shows it.

For each open review item of a report: chooses the true parent; for a value, finds the ground-truth row it
stands for (by lab_test, else by label) — verifies it if the value matches the page, corrects it to the printed
value if not, rejects it if no such row exists; closes page items. It never touches auto-checked values:
those are exactly what the evaluation measures.
"""
from __future__ import annotations

import datetime as _dt
import difflib

from sqlalchemy import select

from careledger import review, schema
from careledger.eval.metrics import norm_label, same_unit, same_value


def match_truth(report_value, truth_rows: list[dict]) -> dict | None:
    if report_value.lab_test_key:
        same = [t for t in truth_rows if t.get("lab_test_key") == report_value.lab_test_key]
        if same:  # a page may print one lab_test twice (mg/dl and mmol/l): prefer the row with this value
            return next((t for t in same if same_value(t["value"], report_value.value_raw)), same[0])
    label = norm_label(report_value.label_text or report_value.label_raw)
    same = [t for t in truth_rows if norm_label(t["label"]) == label]
    if len(same) > 1:
        same = [t for t in same if same_value(t["value"], report_value.value_raw)] or same
    if same:
        return same[0]
    # Last resort: the only row with this value, and only if its name is close to what was read. A right number
    # under the wrong test name is an error a careful person would reject, not verify.
    by_value = [t for t in truth_rows if same_value(t["value"], report_value.value_raw)]
    if len(by_value) == 1 and label_similarity(report_value, by_value[0]["label"]) >= LABEL_SIMILAR:
        return by_value[0]
    return None


LABEL_SIMILAR = 0.6


def label_similarity(report_value, truth_label: str) -> float:
    t = norm_label(truth_label)
    return max(difflib.SequenceMatcher(None, norm_label(x), t).ratio() for x in (report_value.label_text, report_value.label_raw) if x) \
        if (report_value.label_text or report_value.label_raw) else 0.0


def decide(report_value, truth: dict | None, claimed: bool = False) -> tuple[str, str | None, str | None]:
    """What the caregiver does with one shown value: ('verify'|'correct'|'reject'|'duplicate', new value, new unit).
    `claimed`: another value of this report already stands for that row (e.g. the S.I.-unit line of a test the labels
    record once, or an older column of a cumulative table): a careful person rejects it as a duplicate."""
    if truth is None:
        return "reject", None, None
    if claimed:
        return "duplicate", None, None
    value = None if same_value(truth["value"], report_value.value_raw) else truth["value"]
    shown_unit = report_value.unit_text if report_value.unit_text is not None else report_value.unit_raw
    unit = truth["unit"] if truth.get("unit") and not same_unit(shown_unit, truth["unit"]) else None
    return ("verify", None, None) if value is None and unit is None else ("correct", value, unit)


def choose_patient(engine, report_id, patient_id: int, user_id: int) -> None:
    """The parent question comes first; answering it re-routes the report (the patient gate). Asked only if the
    parent was not already chosen from the report's header (step 5), as a person would only see it then."""
    with engine.connect() as c:
        chosen = c.execute(select(schema.reports.c.patient_id).where(schema.reports.c.id == report_id)).scalar()
    if chosen is None:
        review.assign_patient(engine, report_id, patient_id, user_id)


def review_report(engine, report_id, truth_rows: list[dict], patient_id: int, user_id: int, *,
                  collection_date=None) -> None:
    with engine.connect() as c:  # rows already stood for by auto-checked values count as claimed
        claimed = {id(t) for f in c.execute(select(schema.report_values).where(schema.report_values.c.report_id == report_id,
                                                                       schema.report_values.c.status == "auto_checked"))
                   if (t := match_truth(f, truth_rows)) is not None}
    skipped_items: set[int] = set()
    for _ in range(500):
        with engine.connect() as c:
            q = select(schema.review_queue).where(schema.review_queue.c.report_id == report_id,
                                                  schema.review_queue.c.resolved_at.is_(None))
            if skipped_items:
                q = q.where(schema.review_queue.c.id.notin_(skipped_items))
            item = c.execute(
                # questions first, as the review queue serves them: values wait for the answers
                q.order_by((schema.review_queue.c.kind == "grouping").desc(),
                           (schema.review_queue.c.kind == "patient").desc(), schema.review_queue.c.id)
                .limit(1)).first()
            report_value = c.execute(select(schema.report_values).where(schema.report_values.c.id == item.value_id)).first() if item and item.value_id else None
            rep = c.execute(select(schema.reports).where(schema.reports.c.id == report_id)).first() if report_value is not None else None
            has_hl = review._has_highlight(c, report_value) if report_value is not None else True
            needs_date = review._needs_collection_date(c, rep) if rep is not None else False
        if item is None:
            return
        if item.kind == "patient":
            review.assign_patient(engine, report_id, patient_id, user_id)
            continue
        if item.kind == "grouping":  # every eval case is a report of its own: never the same report as another
            review.answer_grouping(engine, item.id, same=False, user_id=user_id)
            continue
        if item.kind == "unreadable_page":
            review.dismiss(engine, item.id, user_id, reason="page_reviewed_manually")
            continue
        if report_value is None or report_value.status not in ("needs_review", "extracted"):
            with engine.begin() as c:  # stale item (value already decided)
                c.execute(schema.review_queue.update().where(schema.review_queue.c.id == item.id)
                          .values(resolved_by=user_id, resolved_at=_dt.datetime.now(_dt.timezone.utc)))
            continue
        truth = match_truth(report_value, truth_rows)
        action, value, unit = decide(report_value, truth, claimed=truth is not None and id(truth) in claimed)
        if action == "reject":
            review.reject(engine, report_value.id, user_id, version=report_value.version, reason="not_a_test_result")
        elif action == "duplicate":
            review.reject(engine, report_value.id, user_id, version=report_value.version, reason="duplicate_row")
        elif not has_hl:
            # Core promise: a value with no highlighted spot on the page cannot be verified; reject it.
            review.reject(engine, report_value.id, user_id, version=report_value.version, reason="unreadable")
        elif needs_date and collection_date is None:
            # No date printed on the page: cannot be verified into the doctor brief; leave unverified.
            skipped_items.add(item.id)
        else:
            claimed.add(id(truth))
            # it corrects to the labelled truth, so an implausible-looking true value is confirmed, as a person would
            review.verify(engine, report_value.id, user_id, version=report_value.version, value=value, unit=unit,
                          confirm=True, collection_date=collection_date if needs_date else None)
    raise RuntimeError(f"review of report {report_id} did not converge")
