import random

import pytest
from fastapi.testclient import TestClient

from careledger.data import load_lab_tests
from careledger.generator import PATIENTS, make_report, render_pdf
from careledger.settings import Settings
from careledger.users import seed_users

SECRET = b"k" * 32
PASSWORD = "pw-test"


@pytest.fixture(scope="session")
def synthetic_pdf(tmp_path_factory) -> bytes:
    spec = make_report(random.Random(31), load_lab_tests(), "basic", PATIENTS[0], n_rows=6)
    return render_pdf(spec, tmp_path_factory.mktemp("api") / "s.pdf", SECRET).read_bytes()


@pytest.fixture
def settings(db, db_url, tmp_path) -> Settings:
    seed_users(db, PASSWORD)
    return Settings(database_url=db_url, data_dir=tmp_path / "var", qr_secret=SECRET,
                    session_secret="test-session", seed_password=PASSWORD)


@pytest.fixture
def client(settings):
    from careledger.api.app import create_app

    with TestClient(create_app(settings, manifest={})) as c:
        yield c


@pytest.fixture
def logged_in(client):
    assert client.post("/api/login", json={"name": "Viplav", "password": PASSWORD}).status_code == 200
    return client
