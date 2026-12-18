"""Append-only, hash-chained audit log (design §7, decisions 009, 018, 025).

- Each row's hash covers the previous row's hash and the row's own fields, so editing or removing a row
  in the middle breaks every later link; verify_chain() names the first broken one.
- Values are never stored: before/after are HMAC(document key, canonical JSON). Deleting a document's key
  (erasure) makes its values unrecoverable without touching the chain.
- Appends take one advisory lock, in the caller's transaction, so the chain stays linear under concurrency.
- The database refuses UPDATE/DELETE/TRUNCATE by trigger. A superuser can still bypass that, and the head
  anchor lives on the same disk: tamper-evident, not tamper-proof (stated in the design).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import insert, select, text
from sqlalchemy.engine import Connection, Engine

from careledger import schema

GENESIS = "0" * 64
_LOCK_KEY = 7243001


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()


def value_hmac(key: bytes | None, value: object) -> str | None:
    if value is None or key is None:
        return None
    return hmac.new(key, _canonical(value), hashlib.sha256).hexdigest()


def _ts(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _row_hash(prev_hash: str, ts: datetime, actor: str, action: str, entity_ref: str, document_id,
              before_hmac, after_hmac, reason) -> str:
    payload = [prev_hash, _ts(ts), actor, action, entity_ref, str(document_id) if document_id else None,
               before_hmac, after_hmac, reason]
    return hashlib.sha256(_canonical(payload)).hexdigest()


def append(conn: Connection, *, actor: str, action: str, entity_ref: str, document_id: uuid.UUID | None = None,
           before: object = None, after: object = None, reason: str | None = None) -> int:
    """Append one event in the caller's transaction. Returns the new row id."""
    conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
    last = conn.execute(select(schema.audit_events.c.hash).order_by(schema.audit_events.c.id.desc()).limit(1)).scalar()
    prev = last or GENESIS
    key = None
    if document_id is not None:
        key = conn.execute(select(schema.documents.c.hmac_key).where(schema.documents.c.id == document_id)).scalar()
    ts = datetime.now(timezone.utc)
    b, a = value_hmac(key, before), value_hmac(key, after)
    h = _row_hash(prev, ts, actor, action, entity_ref, document_id, b, a, reason)
    return conn.execute(insert(schema.audit_events).values(
        ts=ts, actor=actor, action=action, entity_ref=entity_ref, document_id=document_id, before_hmac=b,
        after_hmac=a, reason=reason, prev_hash=prev, hash=h).returning(schema.audit_events.c.id)).scalar_one()


def write_anchor(engine: Engine, path: Path) -> bool:
    """Record the current head (`<id> <hash>`) in a file, after commit. Never raises: the database commit is
    the truth, and a failed anchor write (e.g. Windows locking the file while another thread replaces it) only
    means the next write catches up. Returns whether this write landed."""
    import logging
    import time

    path = Path(path)
    tmp = None
    try:
        with engine.connect() as c:
            head = c.execute(select(schema.audit_events.c.id, schema.audit_events.c.hash)
                             .order_by(schema.audit_events.c.id.desc()).limit(1)).first()
        if head is None:
            return True
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".anchor-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"{head.id} {head.hash}\n")
        for _ in range(50):
            try:
                os.replace(tmp, path)
                tmp = None
                return True
            except PermissionError:
                time.sleep(0.01)
        logging.getLogger("careledger.audit").warning("audit anchor not updated (file busy); next write catches up")
        return False
    except Exception:  # noqa: BLE001 - never fail a committed state change over the anchor
        logging.getLogger("careledger.audit").exception("audit anchor write failed")
        return False
    finally:
        if tmp is not None:
            try:
                os.remove(tmp)
            except OSError:
                pass


def _read_anchor(path: Path) -> tuple[int, str] | None:
    import time

    for _ in range(50):
        try:
            parts = path.read_text(encoding="utf-8").split()
            return (int(parts[0]), parts[1]) if len(parts) == 2 and parts[0].isdigit() else None
        except FileNotFoundError:
            return None
        except PermissionError:
            time.sleep(0.01)
    return None


@dataclass(frozen=True)
class ChainReport:
    ok: bool
    rows: int
    first_bad_id: int | None
    anchor_ok: bool | None
    detail: str


def verify_chain(engine: Engine, anchor_path: Path | None = None) -> ChainReport:
    prev, n, bad, detail = GENESIS, 0, None, "ok"
    by_id: dict[int, str] = {}
    with engine.connect() as c:
        for r in c.execute(select(schema.audit_events).order_by(schema.audit_events.c.id)):
            n += 1
            by_id[r.id] = r.hash
            if bad is not None:
                continue
            expected = _row_hash(prev, r.ts, r.actor, r.action, r.entity_ref, r.document_id, r.before_hmac,
                                 r.after_hmac, r.reason)
            if r.prev_hash != prev:
                bad, detail = r.id, f"row {r.id}: prev_hash does not match row before it"
            elif r.hash != expected:
                bad, detail = r.id, f"row {r.id}: contents do not match its hash"
            prev = r.hash
    anchor_ok = None
    if anchor_path is not None and not Path(anchor_path).exists() and n:
        anchor_ok = False
        if bad is None:
            detail = "no anchor: removed tail rows cannot be detected"
    elif anchor_path is not None and Path(anchor_path).exists():
        anchored = _read_anchor(Path(anchor_path))
        anchored_id, anchored_hash = anchored if anchored else ("?", "")
        anchor_ok = anchored is not None and by_id.get(anchored[0]) == anchored_hash
        if not anchor_ok and bad is None:
            detail = f"anchor {anchored_id} does not match the stored chain (row changed or tail removed)"
    return ChainReport(bad is None, n, bad, anchor_ok, detail)


def reanchor(engine: Engine, anchor_path: Path) -> bool:
    """Point the anchor file at the current head, but only if the stored chain is internally consistent: used once
    after migration 0008 recomputed every hash. A broken chain is never blessed with a fresh anchor."""
    if not verify_chain(engine).ok:
        return False
    return write_anchor(engine, Path(anchor_path))


def main(argv: list[str] | None = None) -> None:
    """python -m careledger.audit verify | reanchor"""
    import argparse

    from careledger.db import make_engine
    from careledger.settings import load_settings

    ap = argparse.ArgumentParser(prog="python -m careledger.audit")
    ap.add_argument("command", choices=["verify", "reanchor"])
    args = ap.parse_args(argv)
    settings = load_settings()
    engine = make_engine(settings.database_url)
    anchor = Path(settings.data_dir) / "audit_anchor"
    if args.command == "reanchor":
        if not reanchor(engine, anchor):
            raise SystemExit("the stored chain is broken: not re-anchored (run `verify` to see where)")
        print(f"anchor rewritten: {anchor}")
        return
    report = verify_chain(engine, anchor)
    print(f"chain ok={report.ok} rows={report.rows} anchor_ok={report.anchor_ok} {report.detail or ''}")


if __name__ == "__main__":
    main()
