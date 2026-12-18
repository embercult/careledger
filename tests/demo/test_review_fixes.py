"""Step 6 independent review fixes."""
from pathlib import Path

import pytest
from sqlalchemy import text

from careledger.demo.replay import DemoMiss, ReplayClient
from careledger.sources.guard import SourceGuard
from tests.demo.helpers import png_bytes
from tests.pipeline.conftest import upload

ROOT = Path(__file__).resolve().parents[2]
PNG = png_bytes()


def test_the_committed_demo_files_are_approved_under_any_qr_secret():
    guard = SourceGuard(b"a different secret, as on a fresh clone", {})
    for pdf in sorted((ROOT / "demo" / "files").glob("*.pdf")):
        verdict = guard.check(pdf.read_bytes())
        assert verdict.approved and verdict.source == "synthetic", (pdf.name, verdict.reason)


def test_a_changed_demo_file_is_not_approved_by_the_list():
    data = next((ROOT / "demo" / "files").glob("*.pdf")).read_bytes() + b"\n%changed"
    assert not SourceGuard(b"a different secret", {}).check(data).approved


def test_a_missing_pack_is_a_clean_miss_not_a_crash(db, settings, report18, tmp_path):
    replay = ReplayClient(db, tmp_path / "never-recorded.jsonl", model="m")
    with pytest.raises(DemoMiss, match="not recorded"):
        replay.generate_json(document_id=upload(db, settings, report18[0]), page_no=1, image_png=PNG, prompt="p",
                             schema={}, step_attempt_id=None)


def test_general_workers_never_take_a_demo_documents_steps(db, settings, report18):
    from careledger.runner.queue import claim

    doc = upload(db, settings, report18[0])
    with db.begin() as c:
        c.execute(text("UPDATE documents SET family_phone = 'demo' WHERE id = :d"), {"d": doc})
    assert claim(db, "a normal worker") is None
    mine = claim(db, "demo", document_id=doc)
    assert mine is not None and mine.document_id == doc


def test_demo_claims_take_only_their_own_document(db, settings, report18):
    from careledger.runner.queue import claim

    other = upload(db, settings, report18[0])
    mine = upload(db, settings, report18[0] + b"\n%mine")
    with db.begin() as c:
        c.execute(text("UPDATE documents SET family_phone = 'demo' WHERE id = :d"), {"d": mine})
    got = claim(db, "demo", document_id=mine)
    assert got.document_id == mine and got.document_id != other


def test_an_unreadable_answer_is_recorded_and_replayed_as_unreadable(db, settings, report18, tmp_path):
    from careledger.demo.replay import RecordingClient
    from careledger.llm.gemini import Truncated

    class Broken:
        model, schema_version = "m", "model_read/1"

        def generate_json(self, **kw):
            raise Truncated("MAX_TOKENS")

    pack = tmp_path / "pack.jsonl"
    doc = upload(db, settings, report18[0])
    kw = {"document_id": doc, "page_no": 1, "image_png": PNG, "prompt": "p", "schema": {}, "step_attempt_id": None}
    with pytest.raises(Truncated):
        RecordingClient(Broken(), pack).generate_json(**kw)
    with pytest.raises(Truncated):  # replays as live did, so the bounded retry behaves the same
        ReplayClient(db, pack, model="m").generate_json(**kw)


def test_record_never_leaves_a_partial_pack(db, settings, tmp_path):
    from careledger.demo.pack import IncompleteRecording, demo_files, record
    from careledger.llm.gemini import RateLimited

    class Busy:
        model, schema_version = "m", "model_read/1"

        def generate_json(self, **kw):
            from datetime import timedelta

            raise RateLimited(timedelta(hours=9), per_day=True)  # a daily limit: hours, so record gives up

    pack = tmp_path / "pack.jsonl"
    pack.write_text("previous pack\n")
    files = demo_files(ROOT / "demo" / "files", settings.qr_secret, only=["basic_1"])
    with pytest.raises(IncompleteRecording):
        record(db, settings, files, pack, client_factory=lambda e, truths: Busy())
    assert pack.read_text() == "previous pack\n"


def test_record_waits_for_a_retry_when_gemini_is_briefly_busy(db, settings, tmp_path, monkeypatch):
    # Seen on the first real recording: one 503 made `record` move on and lose the whole pack.
    from careledger.demo import pack as pack_mod
    from careledger.devseed import GroundTruthClient
    from careledger.llm.gemini import Unavailable

    class BusyOnce(GroundTruthClient):
        calls = 0

        def generate_json(self, **kw):
            BusyOnce.calls += 1
            if BusyOnce.calls == 1:
                raise Unavailable("503: high demand")
            return super().generate_json(**kw)

    def skip_the_wait(_seconds):
        with db.begin() as c:
            c.execute(text("UPDATE steps SET run_after = now() WHERE status = 'queued'"))

    monkeypatch.setattr(pack_mod.time, "sleep", skip_the_wait)
    files = pack_mod.demo_files(ROOT / "demo" / "files", settings.qr_secret, only=["basic_1"])
    pack = tmp_path / "pack.jsonl"
    pack_mod.record(db, settings, files, pack, client_factory=lambda e, truths: BusyOnce(e, truths))
    assert BusyOnce.calls >= 2 and pack.exists()
