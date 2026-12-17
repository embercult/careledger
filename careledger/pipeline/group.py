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

from sqlalchemy import insert, select, text, update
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
    # A lab letterhead alone (no date, no name) is a continuation page, not a new report.
    return key if key[1] or key[2] else None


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


def _identity(rep) -> tuple | None:
    """(lab, collection date, parent) — or None when any is unknown: then nothing is linked or suppressed, because
    two parents' same-day reports from one lab must never be taken for each other (decision 065)."""
    if not _norm(rep.lab_name) or rep.collection_date is None or not (rep.patient_id or normalise_name(rep.header_name)):
        return None
    return _norm(rep.lab_name), rep.collection_date, _who(rep)


def _live(conn, report_id) -> list:
    return conn.execute(select(f).where(f.c.report_id == report_id, f.c.status.notin_(GONE))
                        .order_by(f.c.page_id, f.c.row_index)).all()


def _label(x) -> str:
    return _norm(x.label_text or x.label_raw)


def _values(conn, report_id) -> tuple[dict[str, tuple], set[str]]:
    """(label -> (value as printed, normalised value, fact id) for labels printed once; labels printed more than
    once). A repeated label (glucose fasting and PP both 'Glucose', % and absolute counts) is never matched by name."""
    rows = _live(conn, report_id)
    counts: dict[str, int] = {}
    for x in rows:
        counts[_label(x)] = counts.get(_label(x), 0) + 1
    unique = {_label(x): (x.value_raw, normalise_token(x.value_raw), x.id) for x in rows if counts[_label(x)] == 1}
    return unique, {k for k, n in counts.items() if n > 1}


def _pairs(conn, report_id) -> list:
    return sorted((_label(x), normalise_token(x.value_raw)) for x in _live(conn, report_id))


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
    ident = _identity(rep)
    pairs = _pairs(conn, report_id)
    sig = content_signature(rep.lab_name, rep.collection_date, _who(rep), pairs) if ident else None
    conn.execute(update(r).where(r.c.id == report_id).values(content_signature=sig))
    if ident is None or not pairs:
        return
    # Two workers grouping two copies at once must see each other: one lock per (lab, date).
    conn.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"group|{ident[0]}|{ident[1]}"})
    for original in conn.execute(select(r).where(r.c.content_signature == sig, r.c.id != report_id,
                                                 r.c.duplicate_of.is_(None), r.c.grouped.is_(True))
                                 .order_by(r.c.created_at)).all():
        if _pairs(conn, original.id) != pairs:
            continue  # the original's values changed since (e.g. rejected): this copy is not a duplicate of what shows
        _suppress(conn, [x.id for x in _live(conn, report_id)])
        conn.execute(update(r).where(r.c.id == report_id).values(duplicate_of=original.id))
        conn.execute(update(ri).where(ri.c.report_id == report_id, ri.c.resolved_at.is_(None),
                                      ri.c.kind.in_(("fact", "patient"))).values(resolved_at=_now()))
        audit(conn, actor=ACTOR, action="report.duplicate_suppressed", entity_ref=f"report:{report_id}",
              document_id=document_id, reason=f"same lab, date, parent and all {len(pairs)} values as report:{original.id}")
        return
    candidates = [e for e in conn.execute(select(r).where(r.c.id != report_id, r.c.duplicate_of.is_(None),
                                                          r.c.grouped.is_(True), r.c.collection_date == rep.collection_date)
                                          .order_by(r.c.created_at)).all() if _identity(e) == ident]
    mine, mine_rep = _values(conn, report_id)
    for e in candidates:
        theirs, theirs_rep = _values(conn, e.id)
        shared = (set(mine) & set(theirs)) - mine_rep - theirs_rep
        changed = sorted(k for k in shared if mine[k][1] != theirs[k][1])
        # A test printed more than once counts as changed if its values differ as a multiset; it is never
        # suppressed by name (routing holds it for review instead).
        their_pairs = _pairs(conn, e.id)
        changed += sorted(k for k in mine_rep | theirs_rep
                          if sorted(v for lbl, v in pairs if lbl == k) != sorted(v for lbl, v in their_pairs if lbl == k))
        if not changed or len(shared | (mine_rep & theirs_rep)) * 2 < min(len(set(mine) | mine_rep),
                                                                         len(set(theirs) | theirs_rep)):
            continue
        same = [mine[k][2] for k in shared if k not in changed]
        _suppress(conn, same)
        conn.execute(update(r).where(r.c.id == report_id).values(amends=e.id))
        audit(conn, actor=ACTOR, action="report.amends", entity_ref=f"report:{report_id}", document_id=document_id,
              reason=f"amends report:{e.id}; changed: {', '.join(changed)}; {len(same)} unchanged values suppressed")
        return
    for e in candidates:
        if e.document_id == rep.document_id or abs((rep.created_at - e.created_at).total_seconds()) > SAME_REPORT_WINDOW_S:
            continue
        if {lbl for lbl, _ in pairs} & {lbl for lbl, _ in _pairs(conn, e.id)}:
            continue  # a test printed in both is not a continuation
        conn.execute(insert(ri).values(kind="grouping", report_id=report_id, other_report_id=e.id,
                                       reason="same_report: same lab, collection date and parent, no test in common"))
        audit(conn, actor=ACTOR, action="report.grouping_asked", entity_ref=f"report:{report_id}",
              document_id=document_id, reason=f"same report as report:{e.id}?")
        return


def unlink_copies(conn, report_id, actor: str, why: str) -> list:
    """Undo suppression on this report and on reports that were suppressed against it (after a parent change or a
    rejection made the link wrong): their hidden values return to review, audited one by one. Returns the reports
    touched, for re-routing."""
    touched = [report_id] + list(conn.execute(select(r.c.id).where(
        (r.c.duplicate_of == report_id) | (r.c.amends == report_id))).scalars())
    for rid in touched:
        doc = conn.execute(select(r.c.document_id).where(r.c.id == rid)).scalar()
        hidden = conn.execute(update(f).where(f.c.report_id == rid, f.c.status == "suppressed_duplicate")
                              .values(status="needs_review", version=f.c.version + 1).returning(f.c.id)).scalars().all()
        for fid in hidden:
            conn.execute(insert(ri).values(kind="fact", fact_id=fid, report_id=rid, reason="unlinked"))
            audit(conn, actor=actor, action="fact.unsuppressed", entity_ref=f"fact:{fid}", document_id=doc, reason=why)
        conn.execute(update(r).where(r.c.id == rid).values(duplicate_of=None, amends=None))
    return touched


def unsuppress_label(conn, report_id, label: str, actor: str, why: str) -> list:
    """A value on `report_id` was rejected: copies of that test hidden on reports linked to it come back."""
    out = []
    for rid in conn.execute(select(r.c.id).where((r.c.duplicate_of == report_id) | (r.c.amends == report_id))).scalars():
        doc = conn.execute(select(r.c.document_id).where(r.c.id == rid)).scalar()
        for x in conn.execute(select(f).where(f.c.report_id == rid, f.c.status == "suppressed_duplicate")).all():
            if _label(x) != label:
                continue
            conn.execute(update(f).where(f.c.id == x.id).values(status="needs_review", version=f.c.version + 1))
            conn.execute(insert(ri).values(kind="fact", fact_id=x.id, report_id=rid, reason="unlinked"))
            audit(conn, actor=actor, action="fact.unsuppressed", entity_ref=f"fact:{x.id}", document_id=doc, reason=why)
            out.append(rid)
    return out
