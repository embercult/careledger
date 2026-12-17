"""Step 5: forming reports from pages (design §6, §8; decisions 047, 063-066).

Extract writes one provisional report per document. The group step, run at the start of `route`, then:
1. splits the document's pages into reports by each page's header (lab, collection date, patient name); a page
   without a header continues the report before it;
2. chooses the parent from the header when the name is unique and printed on the page (patient_match);
3. compares each new report's content with earlier reports: an exact match (same lab, collection date, parent and
   every label/value pair) is a duplicate and is suppressed; the same lab, date and parent with some values changed
   is an amendment: its unchanged values are suppressed (already shown) and its changed values go to review;
4. otherwise, if an earlier report from another document has the same lab, collection date and parent, arrived
   within 72 h and shares no test with it, asks a person "same report?" (e.g. a report sent as two photos).
Every automatic decision is audited as worker:group, and a person can override it. The step is idempotent:
a report it has formed is marked `grouped` and never formed twice.
"""
from __future__ import annotations

import hashlib
import json
import uuid

from sqlalchemy import insert, select, update
from sqlalchemy.engine import Connection

from careledger import schema
from careledger.audit import append as audit
from careledger.grounding import normalise_token
from careledger.patient_match import match_patient, normalise_name
from careledger.pipeline.extract import parse_report_date
from careledger.pipeline.words import load_words

r, f, p, rp, ri = schema.reports, schema.facts, schema.pages, schema.report_pages, schema.review_items
ACTOR = "worker:group"


def _key(h: dict | None) -> tuple | None:
    if not h:
        return None
    key = (" ".join((h.get("lab_name") or "").casefold().split()), (h.get("collection_date") or "").strip(),
           normalise_name((h.get("patient") or {}).get("name") if "patient" in h else h.get("patient_name")))
    return key if any(key) else None


def split_pages(headers: list[dict | None]) -> list[list[int]]:
    """Page numbers (1-based) per report: a new report starts when a page's header differs from the last header
    seen; a page with no header joins the report before it (a leading one joins the first report)."""
    groups: list[list[int]] = []
    last = None
    for i, h in enumerate(headers, start=1):
        k = _key(h)
        if groups and (k is None or last is None or k == last):
            groups[-1].append(i)
            last = k or last
        else:
            groups.append([i])
            last = k
    return groups


def group_document(conn: Connection, document_id) -> list:
    """Form this document's reports; returns their ids (all of them, whether formed now or earlier)."""
    reports = conn.execute(select(r).where(r.c.document_id == document_id).order_by(r.c.created_at)).all()
    if not reports:
        return []
    # Lock the document's facts before anything takes the audit lock (route_report's locking rule).
    conn.execute(select(f.c.id).where(f.c.report_id.in_([x.id for x in reports])).order_by(f.c.id).with_for_update())
    if all(x.grouped for x in reports):
        return [x.id for x in reports]
    first = reports[0]
    pages = conn.execute(select(p).where(p.c.document_id == document_id).order_by(p.c.page_no)).all()
    groups = split_pages([pg.header for pg in pages])
    by_no = {pg.page_no: pg for pg in pages}
    ids = [first.id]
    for g in groups[1:]:
        head = next((by_no[n].header for n in g if by_no[n].header), {}) or {}
        rid = uuid.uuid4()
        conn.execute(insert(r).values(id=rid, document_id=document_id, lab_name=head.get("lab_name") or None,
                                      collection_date=parse_report_date(head.get("collection_date")),
                                      report_date=parse_report_date(head.get("report_date"))))
        page_ids = [by_no[n].id for n in g]
        conn.execute(update(rp).where(rp.c.report_id == first.id, rp.c.page_id.in_(page_ids)).values(report_id=rid))
        moved = conn.execute(update(f).where(f.c.report_id == first.id, f.c.page_id.in_(page_ids))
                             .values(report_id=rid).returning(f.c.id)).scalars().all()
        if moved:
            conn.execute(update(ri).where(ri.c.fact_id.in_(moved)).values(report_id=rid))
        conn.execute(update(ri).where(ri.c.report_id == first.id, ri.c.page_id.in_(page_ids)).values(report_id=rid))
        conn.execute(insert(ri).values(kind="patient", report_id=rid, reason="choose_patient"))
        audit(conn, actor=ACTOR, action="report.split", entity_ref=f"report:{rid}", document_id=document_id,
              reason=f"pages {g[0]}-{g[-1]} carry a different header from page {groups[0][0]}")
        ids.append(rid)
    patients = conn.execute(select(schema.patients)).all()
    for rid, g in zip(ids, groups):
        _resolve_patient(conn, rid, [by_no[n] for n in g], patients, document_id)
        _link_copies(conn, rid, document_id)
        conn.execute(update(r).where(r.c.id == rid).values(grouped=True))
    return [x.id for x in reports if x.id not in ids] + ids


def _resolve_patient(conn, report_id, pages, patients, document_id) -> None:
    rep = conn.execute(select(r).where(r.c.id == report_id)).one()
    page = next((pg for pg in pages if pg.header and pg.header.get("patient_name")), None)
    name = page.header["patient_name"] if page else ""
    conn.execute(update(r).where(r.c.id == report_id).values(header_name=name or None))
    if rep.patient_id is not None:
        return  # a person (or an earlier run) already chose
    words = list(load_words(conn, page.id).values()) if page else []
    pid, why = match_patient(name, words, patients)
    if pid is None:
        conn.execute(update(ri).where(ri.c.report_id == report_id, ri.c.kind == "patient", ri.c.resolved_at.is_(None))
                     .values(reason=f"choose_patient: {why}"))
        return
    from careledger.review import _now

    conn.execute(update(r).where(r.c.id == report_id).values(patient_id=pid))
    conn.execute(update(ri).where(ri.c.report_id == report_id, ri.c.kind == "patient", ri.c.resolved_at.is_(None))
                 .values(resolved_at=_now()))
    audit(conn, actor=ACTOR, action="report.patient_assigned", entity_ref=f"report:{report_id}",
          document_id=document_id, before={"patient_id": None}, after={"patient_id": pid}, reason=why)


GONE = ("rejected", "superseded", "suppressed_duplicate")
SAME_REPORT_WINDOW_S = 72 * 3600


def _norm(s: str | None) -> str:
    return " ".join((s or "").casefold().split())


def _who(rep) -> str:
    return f"patient:{rep.patient_id}" if rep.patient_id else f"name:{normalise_name(rep.header_name)}"


def _values(conn, report_id) -> dict[str, tuple]:
    """label -> (value as printed, normalised value, fact id) for the report's live facts."""
    rows = conn.execute(select(f).where(f.c.report_id == report_id, f.c.status.notin_(GONE))).all()
    return {_norm(x.label_text or x.label_raw): (x.value_raw, normalise_token(x.value_raw), x.id) for x in rows}


def content_signature(lab: str | None, collection_date, who: str, pairs) -> str:
    canon = [_norm(lab), collection_date.isoformat() if collection_date else "", who, sorted(pairs)]
    return hashlib.sha256(json.dumps(canon, ensure_ascii=False).encode()).hexdigest()


def _suppress(conn, fact_ids) -> None:
    from careledger.review import _now

    if not fact_ids:
        return
    conn.execute(update(f).where(f.c.id.in_(fact_ids), f.c.status.in_(("extracted", "needs_review", "auto_accepted")))
                 .values(status="suppressed_duplicate", version=f.c.version + 1))
    conn.execute(update(ri).where(ri.c.fact_id.in_(fact_ids), ri.c.resolved_at.is_(None)).values(resolved_at=_now()))


def _link_copies(conn, report_id, document_id) -> None:
    from careledger.review import _now

    rep = conn.execute(select(r).where(r.c.id == report_id)).one()
    mine = _values(conn, report_id)
    pairs = [(k, v[1]) for k, v in mine.items()]
    sig = content_signature(rep.lab_name, rep.collection_date, _who(rep), pairs)
    conn.execute(update(r).where(r.c.id == report_id).values(content_signature=sig))
    if not mine:
        return
    original = conn.execute(select(r).where(r.c.content_signature == sig, r.c.id != report_id, r.c.duplicate_of.is_(None),
                                            r.c.grouped.is_(True)).order_by(r.c.created_at).limit(1)).first()
    if original is not None:
        _suppress(conn, [v[2] for v in mine.values()])
        conn.execute(update(r).where(r.c.id == report_id).values(duplicate_of=original.id))
        conn.execute(update(ri).where(ri.c.report_id == report_id, ri.c.resolved_at.is_(None)).values(resolved_at=_now()))
        audit(conn, actor=ACTOR, action="report.duplicate_suppressed", entity_ref=f"report:{report_id}",
              document_id=document_id, reason=f"same lab, date, parent and all {len(mine)} values as report:{original.id}")
        return
    if not rep.collection_date:
        return  # without a date nothing can be an amendment of something else
    candidates = conn.execute(select(r).where(r.c.id != report_id, r.c.duplicate_of.is_(None), r.c.grouped.is_(True),
                                              r.c.collection_date == rep.collection_date)
                              .order_by(r.c.created_at)).all()
    for e in candidates:
        if _norm(e.lab_name) != _norm(rep.lab_name) or _who(e) != _who(rep):
            continue
        theirs = _values(conn, e.id)
        shared = set(mine) & set(theirs)
        changed = sorted(k for k in shared if mine[k][1] != theirs[k][1])
        if not changed or len(shared) * 2 < min(len(mine), len(theirs)):
            continue
        same = [mine[k][2] for k in shared if k not in changed]
        _suppress(conn, same)
        conn.execute(update(r).where(r.c.id == report_id).values(amends=e.id))
        audit(conn, actor=ACTOR, action="report.amends", entity_ref=f"report:{report_id}", document_id=document_id,
              reason=f"amends report:{e.id}; changed: {', '.join(changed)}; {len(same)} unchanged values suppressed")
        return
    for e in candidates:
        if (e.document_id == rep.document_id or _norm(e.lab_name) != _norm(rep.lab_name) or _who(e) != _who(rep)
                or abs((rep.created_at - e.created_at).total_seconds()) > SAME_REPORT_WINDOW_S):
            continue
        if set(mine) & set(_values(conn, e.id)):
            continue  # a test printed in both is not a continuation
        conn.execute(insert(ri).values(kind="grouping", report_id=report_id, other_report_id=e.id,
                                       reason="same_report: same lab, collection date and parent, no test in common"))
        audit(conn, actor=ACTOR, action="report.grouping_asked", entity_ref=f"report:{report_id}",
              document_id=document_id, reason=f"same report as report:{e.id}?")
        return
