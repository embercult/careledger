"""Human review: verify, correct or reject values; choose the patient; timeline and doctor brief (design §6).

Every state change writes its audit event in the same transaction (actor `user:<name>`). Concurrent
caregivers are handled by an optimistic version check: the loser gets Conflict and nothing is written.
The doctor brief contains only `verified` values (decision 010).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import and_, func, insert, select, update
from sqlalchemy.engine import Connection, Engine

from careledger import schema
from careledger.audit import append as audit, write_anchor

OPEN = ("needs_review", "extracted", "auto_checked")
f, r, ri, p, d = schema.report_values, schema.reports, schema.review_queue, schema.pages, schema.documents


class Conflict(Exception):
    """The value changed since the caregiver loaded it (or it is no longer open)."""


class NotFound(Exception):
    pass


class Implausible(ValueError):
    """A correction outside the test's plausible range: the caregiver must confirm it (confirm=True)."""


def _questions_first(c: Connection, report_id) -> None:
    """A value is decided only once its report's questions are answered: whose report it is, and "same report?"."""
    rep = c.execute(select(r.c.patient_id).where(r.c.id == report_id)).first()
    if rep is not None and rep.patient_id is None:
        raise Conflict("answer the question first: whose report is this?")
    if c.execute(select(ri.c.id).where(ri.c.report_id == report_id, ri.c.kind == "grouping",
                                       ri.c.resolved_at.is_(None))).first():
        raise Conflict("answer the question first: is this the same report?")


def _user_name(c: Connection, user_id: int) -> str:
    return c.execute(select(schema.users.c.name).where(schema.users.c.id == user_id)).scalar_one()


def _doc_of(c: Connection, value_id) -> uuid.UUID:
    return c.execute(select(r.c.document_id).select_from(f.join(r, f.c.report_id == r.c.id))
                     .where(f.c.id == value_id)).scalar_one()


def _now():
    return datetime.now(timezone.utc)


def _anchor(engine: Engine, anchor: Path | None) -> None:
    if anchor is not None:
        write_anchor(engine, anchor)


def _has_highlight(c: Connection, row) -> bool:
    """Core promise: a value can only be verified into the doctor brief if it has a highlighted spot on the page."""
    prov = row.provenance or {}
    bbox = prov.get("bbox")
    if not (isinstance(bbox, list) and len(bbox) == 4):
        return False
    cited = [wid for ids in (prov.get("word_ids") or {}).values() for wid in (ids or [])]
    if not cited:
        return False
    return c.execute(select(schema.words.c.word_id).where(
        schema.words.c.page_id == row.page_id, schema.words.c.word_id.in_(cited)).limit(1)).first() is not None


def _needs_collection_date(c: Connection, rep) -> bool:
    """Decision 077: a report needs a caregiver-confirmed collection date when it has none, or when its page
    headers carry an ungrounded date and no caregiver has confirmed it yet."""
    if rep.collection_date is None:
        return True
    confirmed = c.execute(select(schema.audit_events.c.id).where(
        schema.audit_events.c.action == "report.collection_date_set",
        schema.audit_events.c.entity_ref == f"report:{rep.id}").limit(1)).first() is not None
    if confirmed:
        return False
    heads = c.execute(select(p.c.header).select_from(
        schema.report_pages.join(p, schema.report_pages.c.page_id == p.c.id)
    ).where(schema.report_pages.c.report_id == rep.id)).scalars().all()
    if not heads:
        heads = c.execute(select(p.c.header).where(p.c.document_id == rep.document_id)).scalars().all()
    present = [h for h in heads if h]
    if not present:
        return False
    from careledger.pipeline.extract import parse_report_date

    return not any(h.get("collection_date_grounded") and parse_report_date(h.get("collection_date")) == rep.collection_date
                   for h in present)


def value_view(c: Connection, value_id) -> dict:
    row = c.execute(select(f, p.c.page_no, p.c.width_px, p.c.height_px).select_from(f.join(p, f.c.page_id == p.c.id))
                    .where(f.c.id == value_id)).first()
    if row is None:
        raise NotFound(str(value_id))
    rep = c.execute(select(r).where(r.c.id == row.report_id)).one()
    bbox = (row.provenance or {}).get("bbox")
    words = []
    if bbox:
        cy0, cy1 = bbox[1], bbox[3]
        words = [{"id": w.word_id, "text": w.text, "box": [w.x0, w.y0, w.x1, w.y1]}
                 for w in c.execute(select(schema.words).where(schema.words.c.page_id == row.page_id)
                                    .order_by(schema.words.c.x0))
                 if cy0 - 5 <= (w.y0 + w.y1) / 2 <= cy1 + 5]
    return {"id": str(row.id), "report_id": str(row.report_id), "page_id": row.page_id, "page_no": row.page_no,
            "page_image_url": f"/api/pages/{row.page_id}/image", "page_width_px": row.width_px,
            "page_height_px": row.height_px,
            "cited_word_ids": [i for ids in ((row.provenance or {}).get("word_ids") or {}).values() for i in ids],
            "label_raw": row.label_raw,
            "label_text": row.label_text, "value_raw": row.value_raw, "unit_raw": row.unit_raw,
            "unit_text": row.unit_text, "range_raw": row.range_raw, "flag_raw": row.flag_raw, "bbox": bbox,
            "row_words": words, "gates": row.gates, "status": row.status, "version": row.version,
            "printed_times": _printed_times(c, row), "has_highlight": _has_highlight(c, row),
            "collection_date": rep.collection_date.isoformat() if rep.collection_date else None,
            "needs_collection_date": _needs_collection_date(c, rep)}


def _printed_times(c: Connection, row) -> int:
    """How many live values on this page carry the same test name or normalised test (an older column, or S.I. units)."""
    label = " ".join((row.label_text or row.label_raw or "").casefold().split())
    others = c.execute(select(f.c.label_text, f.c.label_raw, f.c.lab_test_key).where(
        f.c.report_id == row.report_id, f.c.page_id == row.page_id,
        f.c.status.notin_(("rejected", "replaced", "already_shown")))).all()
    return max(1, sum(
        (" ".join((x.label_text or x.label_raw or "").casefold().split()) == label)
        or (row.lab_test_key is not None and x.lab_test_key == row.lab_test_key)
        for x in others))


def next_item(engine: Engine) -> dict | None:
    with engine.connect() as c:
        item = c.execute(
            select(ri, f.c.page_id, f.c.row_index).select_from(ri.outerjoin(f, ri.c.value_id == f.c.id))
            .where(ri.c.resolved_at.is_(None))
            # a report's questions come before its values: a value cannot be decided until they are answered
            .order_by((ri.c.kind == "grouping").desc(), (ri.c.kind == "patient").desc(), (ri.c.kind == "unreadable_page").asc(),
                      ri.c.report_id, f.c.page_id,
                      f.c.row_index, ri.c.id)
            .limit(1)).first()
        if item is None:
            return None
        out = {"item_id": item.id, "kind": item.kind, "reason": item.reason,
               "report_id": str(item.report_id) if item.report_id else None}
        if item.kind in ("patient", "grouping") and item.report_id is not None:
            out["page"] = _first_page(c, item.report_id)
        if item.kind == "grouping" and item.other_report_id is not None:
            out["other_page"] = _first_page(c, item.other_report_id)
            out["other_report_id"] = str(item.other_report_id)
        if item.kind == "unreadable_page" and item.page_id is not None:
            size = c.execute(select(p.c.width_px, p.c.height_px).where(p.c.id == item.page_id)).one()
            out["page"] = {"page_id": item.page_id, "page_image_url": f"/api/pages/{item.page_id}/image",
                           "page_width_px": size.width_px, "page_height_px": size.height_px}
        if item.value_id is not None:
            out["report_value"] = value_view(c, item.value_id)
        return out


def _first_page(c: Connection, report_id) -> dict | None:
    first = c.execute(select(p.c.id, p.c.width_px, p.c.height_px)
                      .select_from(schema.report_pages.join(p, schema.report_pages.c.page_id == p.c.id))
                      .where(schema.report_pages.c.report_id == report_id)
                      .order_by(schema.report_pages.c.ord).limit(1)).first()
    if first is None:  # reports created before report_pages existed for them: fall back to the document
        first = c.execute(select(p.c.id, p.c.width_px, p.c.height_px)
                          .select_from(p.join(r, r.c.document_id == p.c.document_id))
                          .where(r.c.id == report_id).order_by(p.c.page_no).limit(1)).first()
    if first is None:
        return None
    return {"page_id": first.id, "page_image_url": f"/api/pages/{first.id}/image",
            "page_width_px": first.width_px, "page_height_px": first.height_px}


def _resolve_items(c: Connection, user_id: int, *, value_id=None, report_id=None, kind="value") -> None:
    cond = [ri.c.resolved_at.is_(None), ri.c.kind == kind]
    cond.append(ri.c.value_id == value_id if value_id is not None else ri.c.report_id == report_id)
    c.execute(update(ri).where(and_(*cond)).values(resolved_by=user_id, resolved_at=_now()))


def verify(engine: Engine, value_id, user_id: int, *, version: int, value: str | None = None, unit: str | None = None,
           confirm: bool = False, keep_previous: bool = False, collection_date: date | str | None = None,
           anchor: Path | None = None) -> dict:
    """`confirm`: accept a correction outside the plausible range. `keep_previous`: on an amendment, keep the
    earlier report's value too (a same-day re-test), instead of replacing it. `collection_date`: confirm or enter
    the report's collection date once when it was missing or ungrounded (decision 077)."""
    if value is not None:
        value = value.strip()
        if not value:
            raise ValueError("a corrected value cannot be empty")
    if unit is not None:
        unit = unit.strip()
    parsed_date: date | None = None
    if collection_date is not None:
        parsed_date = date.fromisoformat(collection_date) if isinstance(collection_date, str) else collection_date
        from careledger.validate import date_ok

        chk = date_ok(parsed_date, None)
        if chk.result == "fail":
            raise ValueError(chk.detail)
    with engine.begin() as c:
        current = c.execute(select(f).where(f.c.id == value_id)).first()
        if current is None:
            raise NotFound(str(value_id))
        _questions_first(c, current.report_id)
        if not _has_highlight(c, current):
            raise ValueError("this value has no highlighted spot on the page and cannot be verified; reject it instead")
        rep = c.execute(select(r).where(r.c.id == current.report_id)).one()
        if parsed_date is None and _needs_collection_date(c, rep):
            raise ValueError("enter the report's collection date before verifying")
        retire = [] if keep_previous else _amended_values(c, current)  # locked now, before the audit lock (routing's lock order)
        # A human correction is a real change of what the page says; '' and NULL units are the same "no unit".
        shown_unit = current.unit_text if current.unit_text is not None else current.unit_raw
        corrected = (value is not None and value != current.value_raw) or \
            (unit is not None and unit != (shown_unit or ""))
        new_status = "replaced" if corrected else "verified"
        won = c.execute(update(f).where(f.c.id == value_id, f.c.version == version, f.c.status.in_(OPEN))
                        .values(status=new_status, version=f.c.version + 1, reviewed_by=user_id, reviewed_at=_now())
                        .returning(f.c.id)).first()
        if won is None:
            raise Conflict(f"value {value_id} changed or is no longer open")
        name, doc = _user_name(c, user_id), _doc_of(c, value_id)
        if parsed_date is not None:
            c.execute(update(r).where(r.c.id == current.report_id).values(collection_date=parsed_date))
            audit(c, actor=f"user:{name}", action="report.collection_date_set",
                  entity_ref=f"report:{current.report_id}", document_id=doc,
                  before={"collection_date": rep.collection_date.isoformat() if rep.collection_date else None},
                  after={"collection_date": parsed_date.isoformat()})
        result_id = value_id
        if corrected:
            result_id = uuid.uuid4()
            gates = dict(current.gates or {}, corrected_by_human=True)
            from careledger.data import load_lab_tests
            from careledger.normalise import load_units, normalise

            lab_tests = load_lab_tests()
            nv = normalise(current.label_text or current.label_raw, value if value is not None else current.value_raw,
                           unit if unit is not None else (current.unit_text or current.unit_raw), lab_tests,
                           load_units())
            from careledger.validate import plausible

            check = plausible(nv, next((t for t in lab_tests if t.key == nv.lab_test_key), None))
            if check.result == "fail" and not confirm:
                raise Implausible(f"{check.detail}: confirm the correction if the page really says so")
            c.execute(insert(f).values(
                lab_test_key=nv.lab_test_key, loinc=nv.loinc, value_type=nv.value_type, value_num=nv.value_num,
                unit_canonical=nv.unit_canonical, value_canonical=nv.value_canonical,
                id=result_id, report_id=current.report_id, page_id=current.page_id, row_index=current.row_index,
                label_raw=current.label_raw, value_raw=value if value is not None else current.value_raw,
                unit_raw=unit if unit is not None else current.unit_raw, range_raw=current.range_raw,
                flag_raw=current.flag_raw, label_text=current.label_text,
                unit_text=unit if unit is not None else current.unit_text, provenance=current.provenance,
                model_read=current.model_read, gates=gates, status="verified", replaces=value_id, reviewed_by=user_id,
                reviewed_at=_now()))
            audit(c, actor=f"user:{name}", action="value.corrected", entity_ref=f"value:{result_id}", document_id=doc,
                  before={"value": current.value_raw, "unit": current.unit_raw},
                  after={"value": value if value is not None else current.value_raw,
                         "unit": unit if unit is not None else current.unit_raw}, reason=f"replaces {value_id}")
        else:
            audit(c, actor=f"user:{name}", action="value.verified", entity_ref=f"value:{value_id}", document_id=doc,
                  after={"value": current.value_raw, "unit": current.unit_raw})
        _resolve_items(c, user_id, value_id=value_id)
        for old in retire:  # this report amends an earlier one: its value for this test is replaced
            c.execute(update(f).where(f.c.id == old.id).values(status="replaced", version=f.c.version + 1))
            _resolve_items(c, user_id, value_id=old.id)
            audit(c, actor=f"user:{name}", action="value.replaced_by_amendment", entity_ref=f"value:{old.id}",
                  document_id=doc, before={"value": old.value_raw}, reason=f"amended value verified as value:{result_id}")
        from careledger import layouts

        if corrected:
            layouts.revoke(c, current.report_id, f"user:{name}", f"correction of value {value_id}")
        else:
            layouts.record_review_outcome(c, current.report_id, f"user:{name}")
    _anchor(engine, anchor)
    return {"value_id": str(result_id), "status": "verified", "corrected": corrected}


def _amended_values(c, report_value) -> list:
    """The amended report's live values for the same test, if this value's report amends one (locked)."""
    amends = c.execute(select(schema.reports.c.amends).where(schema.reports.c.id == report_value.report_id)).scalar()
    if amends is None:
        return []
    label = " ".join((report_value.label_text or report_value.label_raw or "").casefold().split())
    def lbl(x):
        return " ".join((x.label_text or x.label_raw or "").casefold().split())

    rows = c.execute(select(f).where(f.c.report_id == amends, f.c.status.in_(("needs_review", "auto_checked", "verified")))
                     .order_by(f.c.id).with_for_update()).all()
    mine = c.execute(select(f).where(f.c.report_id == report_value.report_id,
                                     f.c.status.notin_(("rejected", "replaced", "already_shown")))).all()
    hits = [x for x in rows if lbl(x) == label]
    # Retire only a one-to-one match: a test printed twice on either report is never retired by name.
    return hits if len(hits) == 1 and sum(lbl(x) == label for x in mine) == 1 else []


REJECT_REASONS = ("not_a_test_result", "duplicate_row", "unreadable", "other")


def reject(engine: Engine, value_id, user_id: int, *, version: int, reason: str, anchor: Path | None = None) -> dict:
    """Reason codes only, as for dismiss: free text in the immutable audit log could hold a value. A duplicate row
    (the same result printed again, e.g. in S.I. units) is real and was read right, so it does not revoke trust."""
    if reason not in REJECT_REASONS:
        raise ValueError(f"reason must be one of {list(REJECT_REASONS)}")
    with engine.begin() as c:
        current = c.execute(select(f).where(f.c.id == value_id)).first()
        if current is None:
            raise NotFound(str(value_id))
        report_id = current.report_id
        _questions_first(c, report_id)
        is_repeated = _printed_times(c, current) > 1
        won = c.execute(update(f).where(f.c.id == value_id, f.c.version == version, f.c.status.in_(OPEN))
                        .values(status="rejected", version=f.c.version + 1, reviewed_by=user_id, reviewed_at=_now())
                        .returning(f.c.value_raw)).first()
        if won is None:
            raise Conflict(f"value {value_id} changed or is no longer open")
        name = _user_name(c, user_id)
        audit(c, actor=f"user:{name}", action="value.rejected", entity_ref=f"value:{value_id}",
              document_id=_doc_of(c, value_id), before={"value": won.value_raw}, reason=reason)
        _resolve_items(c, user_id, value_id=value_id)
        from careledger import layouts

        if reason != "duplicate_row" or not is_repeated:
            layouts.revoke(c, report_id, f"user:{name}", f"rejection of value {value_id}")
        from careledger.pipeline.group import show_label_again
        from careledger.route import route_report

        label = " ".join((current.label_text or current.label_raw or "").casefold().split())
        for rid in set(show_label_again(c, report_id, label, f"user:{name}",
                                        f"the value it copied (value:{value_id}) was rejected")):
            route_report(c, rid)
    _anchor(engine, anchor)
    return {"value_id": str(value_id), "status": "rejected"}


def assign_patient(engine: Engine, report_id, patient_id: int, user_id: int, anchor: Path | None = None) -> dict:
    with engine.begin() as c:
        exists = c.execute(select(schema.patients.c.id).where(schema.patients.c.id == patient_id)).first()
        # Lock order: the report's values first (as routing and verify do), then the report row.
        c.execute(select(f.c.id).where(f.c.report_id == report_id).order_by(f.c.id).with_for_update())
        report = c.execute(select(r).where(r.c.id == report_id).with_for_update()).first()
        if exists is None or report is None:
            raise NotFound("patient or report")
        changed = report.patient_id is not None and report.patient_id != patient_id
        reopened = []
        if changed:  # regrouping (design §6): values decided under the other patient are checked again
            reopened = c.execute(update(f).where(f.c.report_id == report_id, f.c.status.in_(("verified", "auto_checked")))
                                 .values(status="needs_review", version=f.c.version + 1).returning(f.c.id)).scalars().all()
            for fid in reopened:
                c.execute(insert(ri).values(kind="value", value_id=fid, report_id=report_id, reason="regrouped"))
        c.execute(update(r).where(r.c.id == report_id).values(patient_id=patient_id))
        _resolve_items(c, user_id, report_id=report_id, kind="patient")
        from careledger.route import route_report

        touched = [report_id]
        from careledger.pipeline.group import _link_copies, unlink_copies

        if changed:  # copies linked under the old patient are no longer copies: their hidden values come back
            touched = unlink_copies(c, report_id, f"user:{_user_name(c, user_id)}", "the report's patient changed")
            _link_copies(c, report_id, report.document_id)  # and it may be a copy of the new patient's report
        elif report.resent_of is None and report.amends is None:
            # first choice of patient: with it known, this may be a copy of a report whose patient the header gave
            _link_copies(c, report_id, report.document_id)
        for rid in dict.fromkeys(touched):
            route_report(c, rid)  # the patient gate changed; locks values before the audit lock below
        audit(c, actor=f"user:{_user_name(c, user_id)}", action="report.patient_changed" if changed else "report.patient_assigned",
              entity_ref=f"report:{report_id}", document_id=report.document_id,
              before={"patient_id": report.patient_id}, after={"patient_id": patient_id},
              reason=f"{len(reopened)} decided values back to review" if changed else None)
        from careledger import layouts

        layouts.record_review_outcome(c, report_id, f"user:{_user_name(c, user_id)}")
    _anchor(engine, anchor)
    return {"report_id": str(report_id), "patient_id": patient_id}


def _label(report_value) -> str:
    """Display name of the value's lab_test when normalised (so 'Blood Urea' and 'UREA' are one series)."""
    if report_value.lab_test_key:
        from careledger.data import load_lab_tests

        names = {a.key: a.display_name for a in load_lab_tests()}
        if report_value.lab_test_key in names:
            return names[report_value.lab_test_key]
    return report_value.label_text or report_value.label_raw


def timeline(engine: Engine, patient_id: int) -> list[dict]:
    with engine.connect() as c:
        rows = c.execute(select(f, r.c.collection_date).select_from(f.join(r, f.c.report_id == r.c.id))
                         .where(r.c.patient_id == patient_id, f.c.status.in_(("verified", "auto_checked")))
                         .order_by(r.c.collection_date, f.c.label_text)).all()
    return [{"value_id": str(x.id), "lab_test_key": x.lab_test_key, "label": _label(x), "value": x.value_raw,
             "unit": x.unit_text or x.unit_raw, "collection_date": x.collection_date.isoformat() if x.collection_date else None,
             "status": x.status, "human_verified": x.status == "verified"} for x in rows]


def doctor_brief(engine: Engine, patient_id: int) -> dict:
    """Human-verified values only, grouped by test, newest first, each traceable to its page and caregiver."""
    u = schema.users
    with engine.connect() as c:
        patient = c.execute(select(schema.patients).where(schema.patients.c.id == patient_id)).first()
        if patient is None:
            raise NotFound(str(patient_id))
        rows = c.execute(select(f, r.c.collection_date, r.c.document_id, p.c.page_no, u.c.name.label("caregiver"))
                         .select_from(f.join(r, f.c.report_id == r.c.id).join(p, f.c.page_id == p.c.id)
                                      .outerjoin(u, f.c.reviewed_by == u.c.id))
                         .where(r.c.patient_id == patient_id, f.c.status == "verified",
                                r.c.collection_date.is_not(None))).all()
        rows = [x for x in rows if _has_highlight(c, x)]
        # values a person has not checked yet: the brief never shows them, but says when one is newer
        unchecked = c.execute(select(f.c.lab_test_key, f.c.label_text, f.c.label_raw, r.c.collection_date)
                              .select_from(f.join(r, f.c.report_id == r.c.id))
                              .where(r.c.patient_id == patient_id,
                                     f.c.status.in_(("auto_checked", "needs_review", "extracted")))).all()
    newest_unchecked: dict[str, object] = {}
    for x in unchecked:
        k = x.lab_test_key or f"label:{x.label_text or x.label_raw}"
        when = x.collection_date or datetime.min.date()
        newest_unchecked[k] = max(newest_unchecked.get(k, datetime.min.date()), when)
    groups: dict[str, list] = {}
    for x in rows:  # one entry per lab_test (LOINC) when known, otherwise per printed name
        groups.setdefault(x.lab_test_key or f"label:{x.label_text or x.label_raw}", []).append(x)
    lab_tests = []
    for key in sorted(groups, key=lambda k: _label(groups[k][0]).casefold()):
        values = sorted(groups[key], key=lambda x: x.collection_date or datetime.min.date(), reverse=True)
        latest = values[0].collection_date or datetime.min.date()
        lab_tests.append({"lab_test_key": values[0].lab_test_key, "label": _label(values[0]),
                          "unchecked_newer": key in newest_unchecked and newest_unchecked[key] > latest, "values": [
            {"value_id": str(x.id), "value": x.value_raw, "unit": x.unit_text or x.unit_raw,
             "range": x.range_raw, "flag": x.flag_raw,
             "collection_date": x.collection_date.isoformat() if x.collection_date else None,
             "document_id": str(x.document_id), "page_no": x.page_no, "reviewed_by": x.caregiver} for x in values]})
    return {"patient": {"id": patient.id, "display_name": patient.display_name}, "lab_tests": lab_tests,
            "note": "Only human-verified values are included."}


def reopen(engine: Engine, value_id, user_id: int, *, version: int, anchor: Path | None = None) -> dict:
    """A verified value that turns out wrong goes back to review: out of the doctor brief, audited."""
    with engine.begin() as c:
        won = c.execute(update(f).where(f.c.id == value_id, f.c.version == version, f.c.status == "verified")
                        .values(status="needs_review", version=f.c.version + 1, reviewed_by=None, reviewed_at=None)
                        .returning(f.c.report_id, f.c.value_raw)).first()
        if won is None:
            raise Conflict(f"value {value_id} changed or is not verified")
        c.execute(insert(ri).values(kind="value", value_id=value_id, report_id=won.report_id, reason="reopened"))
        audit(c, actor=f"user:{_user_name(c, user_id)}", action="value.reopened", entity_ref=f"value:{value_id}",
              document_id=_doc_of(c, value_id), before={"value": won.value_raw})
    _anchor(engine, anchor)
    return {"value_id": str(value_id), "status": "needs_review"}


def reject_report(engine: Engine, report_id, user_id: int, *, anchor: Path | None = None) -> dict:
    """"Not one of ours": a report of someone outside the family. Every value is rejected, its questions close, and
    what copies of it hid comes back to review. Only for a report whose patient is not known: once a patient is
    chosen, change the patient instead."""
    with engine.begin() as c:
        # Lock order as in routing and assign_patient: the report's values first, then the report row.
        c.execute(select(f.c.id).where(f.c.report_id == report_id).order_by(f.c.id).with_for_update())
        rep = c.execute(select(r).where(r.c.id == report_id).with_for_update()).first()
        if rep is None:
            raise NotFound(str(report_id))
        if rep.patient_id is not None:
            raise Conflict("this report already has a patient: choose another patient instead")
        name = _user_name(c, user_id)
        from careledger.pipeline.group import unlink_copies
        from careledger.route import route_report

        for rid in unlink_copies(c, report_id, f"user:{name}", "the report it copied is not one of ours"):
            if rid != report_id:
                route_report(c, rid)
        ids = c.execute(update(f).where(f.c.report_id == report_id,
                                        f.c.status.in_(OPEN + ("verified", "already_shown")))
                        .values(status="rejected", version=f.c.version + 1, reviewed_by=user_id, reviewed_at=_now())
                        .returning(f.c.id)).scalars().all()
        c.execute(update(ri).where(ri.c.report_id == report_id, ri.c.resolved_at.is_(None))
                  .values(resolved_by=user_id, resolved_at=_now()))
        audit(c, actor=f"user:{name}", action="report.not_ours", entity_ref=f"report:{report_id}",
              document_id=rep.document_id, reason="not_ours")
    _anchor(engine, anchor)
    return {"report_id": str(report_id), "rejected": len(ids)}


DISMISS_REASONS = {"page_not_a_lab_table", "page_reviewed_manually", "duplicate_page", "unreadable_scan"}


def answer_grouping(engine: Engine, item_id: int, *, same: bool, user_id: int, anchor: Path | None = None) -> dict:
    """Answer "same report?". Same: the newer report's pages and values join the earlier report, decided values go
    back to review (regrouping, design §6) and the newer report is removed. Different: both stay. Both re-route."""
    from careledger.route import route_report

    with engine.begin() as c:
        item = c.execute(select(ri).where(ri.c.id == item_id).with_for_update()).first()
        if item is None:
            raise NotFound(str(item_id))
        if item.kind != "grouping" or item.resolved_at is not None:
            raise Conflict("this question was already answered")
        new, old = item.report_id, item.other_report_id
        # Routing's lock order: values first, then the audit lock.
        c.execute(select(f.c.id).where(f.c.report_id.in_([new, old])).order_by(f.c.id).with_for_update())
        name = _user_name(c, user_id)
        doc = c.execute(select(r.c.document_id).where(r.c.id == new)).scalar()
        c.execute(update(ri).where(ri.c.id == item_id).values(resolved_by=user_id, resolved_at=_now()))
        if not same:
            audit(c, actor=f"user:{name}", action="report.grouping_answered", entity_ref=f"report:{new}",
                  document_id=doc, reason=f"not the same report as report:{old}")
            route_report(c, new)
            result = {"item_id": item_id, "merged": False}
        else:
            last = c.execute(select(func.coalesce(func.max(schema.report_pages.c.ord), 0))
                             .where(schema.report_pages.c.report_id == old)).scalar()
            c.execute(update(schema.report_pages).where(schema.report_pages.c.report_id == new)
                      .values(report_id=old, ord=schema.report_pages.c.ord + last))
            reopened = c.execute(update(f).where(f.c.report_id == new, f.c.status.in_(("verified", "auto_checked")))
                                 .values(status="needs_review", version=f.c.version + 1).returning(f.c.id)).scalars().all()
            for fid in reopened:
                c.execute(insert(ri).values(kind="value", value_id=fid, report_id=old, reason="regrouped"))
                audit(c, actor=f"user:{name}", action="value.regrouped", entity_ref=f"value:{fid}", document_id=doc,
                      reason=f"joined report:{old}; checked again")
            c.execute(update(f).where(f.c.report_id == new).values(report_id=old))
            c.execute(update(ri).where(ri.c.report_id == new, ri.c.kind == "patient", ri.c.resolved_at.is_(None))
                      .values(resolved_by=user_id, resolved_at=_now()))
            # Other questions about the merged report now ask about the report it joined; a question that would
            # now compare the report with itself is closed.
            c.execute(update(ri).where(ri.c.other_report_id == new).values(other_report_id=old))
            c.execute(update(ri).where(ri.c.report_id == new).values(report_id=old))
            c.execute(update(ri).where(ri.c.kind == "grouping", ri.c.report_id == old, ri.c.other_report_id == old,
                                       ri.c.resolved_at.is_(None)).values(resolved_by=user_id, resolved_at=_now()))
            gone = c.execute(select(r).where(r.c.id == new)).one()
            if gone.trust_counted and gone.layout_fingerprint:  # its pages now count under the report they joined
                c.execute(update(schema.layouts).where(schema.layouts.c.fingerprint == gone.layout_fingerprint)
                          .values(clean_verified_reports=func.greatest(schema.layouts.c.clean_verified_reports - 1, 0)))
            c.execute(update(r).where(r.c.resent_of == new).values(resent_of=old))
            c.execute(update(r).where(r.c.amends == new).values(amends=old))
            c.execute(r.delete().where(r.c.id == new))
            from careledger.pipeline.group import _identity, _pairs, _who, content_signature

            kept = c.execute(select(r).where(r.c.id == old)).one()
            c.execute(update(r).where(r.c.id == old).values(content_signature=content_signature(
                kept.lab_name, kept.collection_date, _who(kept), _pairs(c, old)) if _identity(kept) else None))
            audit(c, actor=f"user:{name}", action="report.merged", entity_ref=f"report:{old}", document_id=doc,
                  reason=f"report:{new} joined it; {len(reopened)} decided values back to review")
            result = {"item_id": item_id, "merged": True}
        route_report(c, old)
        from careledger import layouts

        layouts.record_review_outcome(c, old, f"user:{name}")
    _anchor(engine, anchor)
    return result


def dismiss(engine: Engine, item_id: int, user_id: int, *, reason: str, anchor: Path | None = None) -> dict:
    """Close a page-level review item (a page the model could not read, or with no rows). Reason codes only:
    free text in the immutable audit log could hold a value that erasure could not remove."""
    if reason not in DISMISS_REASONS:
        raise ValueError(f"reason must be one of {sorted(DISMISS_REASONS)}")
    with engine.begin() as c:
        item = c.execute(select(ri).where(ri.c.id == item_id).with_for_update()).first()
        if item is None:
            raise NotFound(str(item_id))
        if item.kind != "unreadable_page" or item.resolved_at is not None:
            raise Conflict("only open page items can be dismissed")
        c.execute(update(ri).where(ri.c.id == item_id).values(resolved_by=user_id, resolved_at=_now()))
        doc = c.execute(select(r.c.document_id).where(r.c.id == item.report_id)).scalar()
        audit(c, actor=f"user:{_user_name(c, user_id)}", action="review.dismissed", entity_ref=f"review_queue:{item_id}",
              document_id=doc, reason=reason)
        from careledger import layouts

        layouts.record_review_outcome(c, item.report_id, f"user:{_user_name(c, user_id)}")
    _anchor(engine, anchor)
    return {"item_id": item_id, "status": "dismissed"}
