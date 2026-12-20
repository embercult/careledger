"""Layout trust (design §6, decision 031; pulled into step 3): a layout is trusted after K reports on it were
fully verified with zero corrections; any later human correction or rejection revokes it, and values it let
through automatically go back to review."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.engine import Connection

from careledger import schema
from careledger.audit import append as audit

K = 3
CLEAN_MIN_VALUES = 5  # three one-value reports must not earn a layout's trust
f, r, ri, lay = schema.report_values, schema.reports, schema.review_queue, schema.layouts
OPEN = ("extracted", "needs_review", "auto_checked")


def _now():
    return datetime.now(timezone.utc)


def record_review_outcome(conn: Connection, report_id, actor: str) -> None:
    """Call after a review action. Counts the report once it is fully verified with no corrections."""
    rep = conn.execute(select(r).where(r.c.id == report_id).with_for_update()).one()
    if rep.layout_fingerprint is None or rep.trust_counted:
        return
    statuses = [x.status for x in conn.execute(select(f.c.status, f.c.replaces).where(f.c.report_id == report_id))]
    corrected = conn.execute(select(f.c.id).where(f.c.report_id == report_id, f.c.replaces.is_not(None))).first()
    if not statuses or any(s in OPEN for s in statuses):
        return  # not finished
    if corrected or any(s in ("rejected", "replaced") for s in statuses):
        return  # finished, but not clean
    if statuses.count("verified") < CLEAN_MIN_VALUES:
        return  # too small to say much about the layout
    if rep.amends is not None or rep.resent_of is not None or "already_shown" in statuses:
        return  # a copy or an amendment: its values were mostly checked on the earlier report, not here
    photo = conn.execute(select(schema.pages.c.id).join(schema.report_pages, schema.report_pages.c.page_id == schema.pages.c.id)
                         .where(schema.report_pages.c.report_id == report_id,
                                schema.pages.c.word_source != "text_layer")).first()
    open_page_items = conn.execute(select(ri.c.id).where(ri.c.report_id == report_id, ri.c.kind == "unreadable_page",
                                                         ri.c.resolved_at.is_(None))).first()
    if photo or open_page_items or not rep.lab_name:
        return  # trust is earned on text pages of an identified lab, with nothing left unread
    conn.execute(update(r).where(r.c.id == report_id).values(trust_counted=True))
    layout = conn.execute(update(lay).where(lay.c.fingerprint == rep.layout_fingerprint)
                          .values(clean_verified_reports=lay.c.clean_verified_reports + 1)
                          .returning(lay.c.clean_verified_reports, lay.c.trusted)).one()
    if layout.clean_verified_reports >= K and not layout.trusted:
        conn.execute(update(lay).where(lay.c.fingerprint == rep.layout_fingerprint)
                     .values(trusted=True, trusted_at=_now(), revoked_at=None))
        reroute_layout(conn, rep.layout_fingerprint)
        audit(conn, actor=actor, action="layout.trusted", entity_ref=f"layout:{rep.layout_fingerprint}",
              reason=f"{layout.clean_verified_reports} reports verified with no corrections")


def reroute_layout(conn: Connection, fingerprint: str, *, revoke_reason: str | None = None) -> None:
    from careledger.route import route_report

    reports = conn.execute(select(r.c.id).where(r.c.layout_fingerprint == fingerprint)).scalars().all()
    for rid in reports:
        if conn.execute(select(f.c.id).where(f.c.report_id == rid, f.c.status.in_(OPEN))).first():
            route_report(conn, rid, revoke_reason=revoke_reason)


def revoke(conn: Connection, report_id, actor: str, reason: str) -> None:
    """A human corrected or rejected a value on this report's layout: trust is gone, and every value the
    layout let through automatically goes back to a person."""
    fp = conn.execute(select(r.c.layout_fingerprint).where(r.c.id == report_id)).scalar()
    if fp is None:
        return
    layout = conn.execute(select(lay).where(lay.c.fingerprint == fp).with_for_update()).first()
    if layout is None or (not layout.trusted and layout.clean_verified_reports == 0):
        return
    conn.execute(update(lay).where(lay.c.fingerprint == fp)
                 .values(trusted=False, clean_verified_reports=0, revoked_at=_now()))
    # Re-route every report on the layout: values it auto-checked go back to review with their gates
    # recomputed ('layout trust revoked'), a value.routed audit event and a review item.
    reroute_layout(conn, fp, revoke_reason=reason)
    audit(conn, actor=actor, action="layout.revoked", entity_ref=f"layout:{fp}", reason=reason)
