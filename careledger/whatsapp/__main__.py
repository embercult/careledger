"""python -m careledger.whatsapp senders add +91… LABEL | senders list | senders remove +91…

The family phones allowed to send reports (decision 012: several family phones). Stored as digits with the
country code, as Meta's wa_id."""
from __future__ import annotations

import argparse

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from careledger import schema
from careledger.whatsapp.webhook import normalise_phone


def add_sender(engine, phone: str, label: str | None) -> str:
    digits = normalise_phone(phone)
    if len(digits) < 8:
        raise ValueError(f"not a phone number: {phone!r}")
    with engine.begin() as c:
        c.execute(insert(schema.allowed_senders).values(phone=digits, label=label)
                  .on_conflict_do_update(index_elements=["phone"], set_={"label": label}))
    return digits


def list_senders(engine) -> list[tuple[str, str | None]]:
    with engine.connect() as c:
        return [tuple(r) for r in c.execute(select(schema.allowed_senders.c.phone, schema.allowed_senders.c.label)
                                            .order_by(schema.allowed_senders.c.phone))]


def main(argv: list[str] | None = None) -> None:
    from careledger.db import make_engine
    from careledger.settings import resolve_database_url

    ap = argparse.ArgumentParser(prog="python -m careledger.whatsapp")
    ap.add_argument("what", choices=["senders"])
    ap.add_argument("action", choices=["add", "list", "remove"])
    ap.add_argument("phone", nargs="?")
    ap.add_argument("label", nargs="?")
    args = ap.parse_args(argv)
    engine = make_engine(resolve_database_url())
    if args.action == "add":
        print(f"allowed: {add_sender(engine, args.phone, args.label)}")
    elif args.action == "remove":
        with engine.begin() as c:
            c.execute(delete(schema.allowed_senders).where(schema.allowed_senders.c.phone == normalise_phone(args.phone)))
    for phone, label in list_senders(engine):
        print(f"{phone}  {label or ''}")


if __name__ == "__main__":
    main()
