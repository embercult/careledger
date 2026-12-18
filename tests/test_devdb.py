import subprocess

import pytest

from careledger.devdb import start_with_recovery


class Clock:
    def __init__(self):
        self.t = 0.0

    def sleep(self, s):
        self.t += s

    def now(self):
        return self.t


def test_devdb_waits_when_crash_recovery_outlasts_pgserver(tmp_path):
    (tmp_path / "postmaster.pid").write_text("123\n")  # left by a crash
    clock, said, calls = Clock(), [], []

    def get_server(path, cleanup_mode):
        calls.append(clock.now())
        if len(calls) == 1:
            raise subprocess.TimeoutExpired("pg_ctl", 10)
        return "server"

    ready_at = 30.0
    srv = start_with_recovery(get_server, tmp_path, cleanup_mode=None,
                              is_ready=lambda: clock.now() >= ready_at, sleep=clock.sleep, now=clock.now,
                              say=said.append)
    assert srv == "server" and len(calls) == 2 and calls[1] >= ready_at
    assert any("recovering after a crash" in s for s in said)
    assert (tmp_path / "postmaster.pid").exists()  # nothing in the data folder is deleted


def test_devdb_gives_up_after_the_limit_without_deleting_anything(tmp_path):
    (tmp_path / "PG_VERSION").write_text("16")
    clock = Clock()

    def get_server(path, cleanup_mode):
        raise subprocess.TimeoutExpired("pg_ctl", 10)

    with pytest.raises(SystemExit, match="did not become ready within 120 s"):
        start_with_recovery(get_server, tmp_path, cleanup_mode=None, is_ready=lambda: False, sleep=clock.sleep,
                            now=clock.now, say=lambda s: None)
    assert (tmp_path / "PG_VERSION").exists()
