import json
import random

import pytest

from careledger.data import load_lab_tests
from careledger.generator import PATIENTS, ground_truth, make_report, render_pdf
from careledger.intake import ingest
from careledger.runner.queue import claim
from careledger.settings import Settings
from careledger.sources.guard import SourceGuard

SECRET = b"k" * 32


@pytest.fixture
def settings(db, db_url, tmp_path) -> Settings:
    return Settings(database_url=db_url, data_dir=tmp_path / "var", qr_secret=SECRET,
                    session_secret="s", seed_password="p")


@pytest.fixture(scope="session")
def report18(tmp_path_factory):
    """An 18-row basic report (2 pages) and its ground truth."""
    spec = make_report(random.Random(41), load_lab_tests(), "basic", PATIENTS[0], n_rows=18)
    pdf = render_pdf(spec, tmp_path_factory.mktemp("p") / "r18.pdf", SECRET).read_bytes()
    return pdf, ground_truth(spec)


def upload(db, settings, data: bytes, manifest=None):
    return ingest(db, settings, SourceGuard(SECRET, manifest or {}), data=data, filename="f", mime="",
                  channel="upload", channel_message_id=None, family_phone=None, user_id=None).document_id


def claim_step(db, step: str):
    c = claim(db, "test")
    assert c is not None and c.step == step, c
    return c


@pytest.fixture
def logged_in_client(settings):
    from fastapi.testclient import TestClient

    from careledger.api.app import create_app
    from careledger.users import seed_users

    seed_users_engine = __import__("careledger.db", fromlist=["make_engine"]).make_engine(settings.database_url)
    seed_users(seed_users_engine, "pw")
    seed_users_engine.dispose()
    with TestClient(create_app(settings, manifest={})) as c:
        assert c.post("/api/login", json={"name": "Viplav", "password": "pw"}).status_code == 200
        yield c
