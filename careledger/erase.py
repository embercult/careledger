"""Erasure (decisions 025 and 074): remove one document and everything read from it, then destroy its key.

    python -m careledger.erase <document_id> [--yes]

What goes, in one transaction: the document's pages, words, reports and their values, review items, steps and
attempts, model calls and cached answers, its WhatsApp inbox row and the replies to it; then the page images and
the stored file (kept only while a repeated file still shares it). The document row stays as a tombstone with
status `erased`, no key, no file and no fingerprint, so the same file sent again is read afresh. The audit log
keeps its entries (it can only be added to) but they held only fingerprints made with the document's key, which
is now gone, so they no longer match anything. One `document.erased` event records the erasure, with counts only.

Values a resent report or an amendment hid because this document showed them come back to review.
"""
from __future__ import annotations

import argparse
import uuid
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

from careledger.audit import append as audit, write_anchor


def erase(engine: Engine, document_id, user_id: int, *, data_dir: Path) -> dict:
    from careledger.review import NotFound, _user_name

    data_dir = Path(data_dir)
    files: list[Path] = []
    with engine.begin() as c:
        doc = c.execute(text("SELECT id, blob_ref, status FROM documents WHERE id = :d FOR UPDATE"),
                        {"d": document_id}).first()
        if doc is None:
            raise NotFound(str(document_id))
        if doc.status == "erased":
            return {"document_id": str(document_id), "values": 0, "already": True}
        p = {"d": document_id}
        reports = c.execute(text("SELECT id FROM reports WHERE document_id = :d"), p).scalars().all()
        rp = {"r": list(reports)}
        foreign = c.execute(text("SELECT count(*) FROM report_pages x JOIN pages pg ON pg.id = x.page_id "
                                 "WHERE x.report_id = ANY(:r) AND pg.document_id <> :d"), {**rp, **p}).scalar()
        if foreign:
            raise ValueError("a report of this document also holds pages of another document (they were merged): "
                             "erase that document too")
        # Copies of this document's reports: what they hid because this one showed it comes back to a person.
        for other in c.execute(text("SELECT id FROM reports WHERE (resent_of = ANY(:r) OR amends = ANY(:r)) "
                                    "AND document_id <> :d"), {**rp, **p}).scalars():
            back = c.execute(text("UPDATE report_values SET status = 'needs_review', version = version + 1 "
                                  "WHERE report_id = :o AND status = 'already_shown' RETURNING id"),
                             {"o": other}).scalars().all()
            for vid in back:
                c.execute(text("INSERT INTO review_queue (kind, value_id, report_id, reason) "
                               "VALUES ('value', :v, :o, 'unlinked')"), {"v": vid, "o": other})
            c.execute(text("UPDATE reports SET resent_of = NULL, amends = NULL WHERE id = :o"), {"o": other})
        values = c.execute(text("SELECT id FROM report_values WHERE report_id = ANY(:r)"), rp).scalars().all()
        vp = {"v": list(values)}
        c.execute(text("DELETE FROM review_queue WHERE report_id = ANY(:r) OR other_report_id = ANY(:r) "
                       "OR value_id = ANY(:v)"), {**rp, **vp})
        c.execute(text("UPDATE report_values SET replaces = NULL WHERE id = ANY(:v)"), vp)
        c.execute(text("DELETE FROM report_values WHERE id = ANY(:v)"), vp)
        c.execute(text("DELETE FROM report_pages WHERE report_id = ANY(:r)"), rp)
        c.execute(text("UPDATE reports SET resent_of = NULL, amends = NULL WHERE id = ANY(:r)"), rp)
        c.execute(text("DELETE FROM reports WHERE id = ANY(:r)"), rp)
        images = c.execute(text("SELECT image_ref FROM pages WHERE document_id = :d"), p).scalars().all()
        files += [data_dir / i for i in images if i]
        c.execute(text("DELETE FROM words WHERE page_id IN (SELECT id FROM pages WHERE document_id = :d)"), p)
        c.execute(text("UPDATE review_queue SET page_id = NULL WHERE page_id IN "
                       "(SELECT id FROM pages WHERE document_id = :d)"), p)
        c.execute(text("DELETE FROM pages WHERE document_id = :d"), p)
        c.execute(text("UPDATE llm_calls SET step_attempt_id = NULL WHERE document_id = :d"), p)
        c.execute(text("DELETE FROM step_attempts WHERE step_id IN (SELECT id FROM steps WHERE document_id = :d)"), p)
        c.execute(text("DELETE FROM steps WHERE document_id = :d"), p)
        c.execute(text("DELETE FROM llm_calls WHERE document_id = :d"), p)
        c.execute(text("DELETE FROM llm_cache WHERE document_id = :d"), p)
        msgs = c.execute(text("DELETE FROM whatsapp_inbox WHERE document_id = :d RETURNING message_id"),
                         p).scalars().all()
        if msgs:
            c.execute(text("DELETE FROM whatsapp_outbox WHERE in_reply_to = ANY(:m)"), {"m": list(msgs)})
        shared = doc.blob_ref and c.execute(text("SELECT count(*) FROM documents WHERE blob_ref = :b AND id <> :d"),
                                            {"b": doc.blob_ref, **p}).scalar()
        if doc.blob_ref and not shared:
            files.append(data_dir / doc.blob_ref)
        c.execute(text("UPDATE documents SET status = 'erased', hmac_key = NULL, blob_ref = NULL, family_phone = NULL, "
                       "channel_message_id = NULL, sha256 = :tomb, page_count = NULL WHERE id = :d"),
                  {"tomb": f"erased:{uuid.uuid4().hex}", **p})
        audit(c, actor=f"user:{_user_name(c, user_id)}", action="document.erased", entity_ref=f"document:{document_id}",
              document_id=document_id, reason=f"{len(values)} values, {len(reports)} reports, {len(images)} pages")
    for f in files:  # after the commit: a failed transaction never leaves rows pointing at deleted files
        f.unlink(missing_ok=True)
    write_anchor(engine, data_dir / "audit_anchor")
    return {"document_id": str(document_id), "values": len(values), "reports": len(reports), "pages": len(images)}


def main(argv: list[str] | None = None) -> None:
    from careledger.db import make_engine
    from careledger.settings import load_settings

    ap = argparse.ArgumentParser(prog="python -m careledger.erase")
    ap.add_argument("document_id", type=uuid.UUID)
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    ap.add_argument("--user", type=int, default=1, help="the caregiver's user id recorded in the audit log")
    args = ap.parse_args(argv)
    if not args.yes and input(f"Erase document {args.document_id} and everything read from it? This cannot be "
                              "undone. Type yes: ").strip().lower() != "yes":
        raise SystemExit("not erased")
    settings = load_settings()
    print(erase(make_engine(settings.database_url), args.document_id, args.user, data_dir=settings.data_dir))


if __name__ == "__main__":
    main()
