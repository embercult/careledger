import pytest

from careledger.devseed import seed
from careledger.settings import Settings


def test_devseed_refuses_a_remote_database(db, tmp_path):
    remote = Settings(database_url="postgresql+psycopg://u@db.example.com/careledger", data_dir=tmp_path,
                      qr_secret=b"k" * 32, session_secret="s", seed_password="p")
    with pytest.raises(SystemExit, match="local"):
        seed(db, remote, n=1)
