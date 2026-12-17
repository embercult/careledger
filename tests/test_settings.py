import pytest

from careledger import devdb
from careledger.settings import load_settings


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no .env here
    for k, v in {"QR_SECRET": "ab" * 32, "SESSION_SECRET": "s", "SEED_PASSWORD": "p"}.items():
        monkeypatch.setenv(k, v)
    return monkeypatch


def test_devdb_shorthand_resolves(env):
    env.setenv("DATABASE_URL", "devdb")
    env.setattr(devdb, "database_url", lambda: "postgresql+psycopg://postgres:@127.0.0.1:1/careledger")
    assert load_settings().database_url.endswith(":1/careledger")


def test_missing_secret_is_an_error(env):
    env.setenv("DATABASE_URL", "postgresql://x")
    env.delenv("QR_SECRET")
    with pytest.raises(RuntimeError, match="QR_SECRET"):
        load_settings()
