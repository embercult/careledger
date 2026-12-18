"""The two seeded local users and password checks (scrypt)."""
from __future__ import annotations

import hashlib
import hmac
import secrets

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine

from careledger import schema

SEED_USERS = ("Viplav", "Sibling")
_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return f"scrypt${salt.hex()}${digest.hex()}"


def _check(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=_N, r=_R, p=_P)
    return hmac.compare_digest(digest.hex(), digest_hex)


def seed_users(engine: Engine, password: str) -> None:
    """SEED_PASSWORD is the only way to set a password, so a changed one replaces the stored hash."""
    with engine.begin() as c:
        for name in SEED_USERS:
            stored = c.execute(select(schema.users.c.password_hash).where(schema.users.c.name == name)).scalar()
            if stored is None:
                c.execute(insert(schema.users).values(name=name, password_hash=hash_password(password))
                          .on_conflict_do_nothing(index_elements=["name"]))
            elif not _check(password, stored):
                c.execute(schema.users.update().where(schema.users.c.name == name)
                          .values(password_hash=hash_password(password)))


def verify_login(engine: Engine, name: str, password: str) -> int | None:
    with engine.connect() as c:
        row = c.execute(select(schema.users.c.id, schema.users.c.password_hash)
                        .where(schema.users.c.name == name)).first()
    if row is None:
        _check(password, hash_password("x"))  # same work for unknown names
        return None
    return row.id if _check(password, row.password_hash) else None
