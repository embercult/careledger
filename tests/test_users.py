from sqlalchemy import select

from careledger import schema
from careledger.users import seed_users, verify_login


def test_seed_is_idempotent(db):
    seed_users(db, "pw-test")
    seed_users(db, "pw-test")
    with db.connect() as c:
        names = [r.name for r in c.execute(select(schema.users.c.name))]
    assert sorted(names) == ["Sibling", "Viplav"]


def test_login(db):
    seed_users(db, "pw-test")
    uid = verify_login(db, "Viplav", "pw-test")
    assert isinstance(uid, int)
    assert verify_login(db, "Viplav", "wrong") is None
    assert verify_login(db, "Nobody", "pw-test") is None
    with db.connect() as c:
        h = c.execute(select(schema.users.c.password_hash).where(schema.users.c.name == "Viplav")).scalar_one()
    assert h.startswith("scrypt$") and "pw-test" not in h


def test_seed_with_new_password_replaces_old(db):
    seed_users(db, "old password")
    seed_users(db, "new password")
    assert verify_login(db, "Viplav", "new password") is not None
    assert verify_login(db, "Viplav", "old password") is None
