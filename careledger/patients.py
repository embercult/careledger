"""The two fictional parents. Migration 0002 seeds them; seed_patients() is the same seed, idempotent."""
from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine

from careledger import schema

PATIENTS = (
    {"display_name": "Sushila Devi", "name_variants": ["Sushila Devi", "Mrs. Sushila Devi", "SUSHILA DEVI"],
     "sex": "F", "birth_year": 1958},
    {"display_name": "Ramesh Kumar", "name_variants": ["Ramesh Kumar", "Mr. Ramesh Kumar", "RAMESH KUMAR"],
     "sex": "M", "birth_year": 1954},
)


def seed_patients(engine: Engine) -> None:
    with engine.begin() as c:
        for p in PATIENTS:
            c.execute(insert(schema.patients).values(**p).on_conflict_do_nothing(index_elements=["display_name"]))
