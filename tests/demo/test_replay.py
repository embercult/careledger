import pytest
from sqlalchemy import text

from careledger.demo.replay import DemoMiss, RecordingClient, ReplayClient
from careledger.llm.gemini import SourceNotApproved
from careledger.runner.queue import claim
from tests.demo.helpers import png_bytes
from tests.pipeline.conftest import upload
from tests.pipeline.test_extract import _prepare

PNG = png_bytes()


class Inner:
    model, schema_version = "gemini-x", "model_read/1"

    def __init__(self, answer):
        self.answer, self.calls = answer, 0

    def generate_json(self, **kw):
        self.calls += 1
        return self.answer


def _doc(db, settings, report18):
    return upload(db, settings, report18[0])


def test_replay_hit_returns_the_recorded_answer_even_for_another_document(db, settings, report18, tmp_path):
    pack = tmp_path / "pack.jsonl"
    rec = RecordingClient(Inner({"rows": [1]}), pack)
    first, second = _doc(db, settings, report18), upload(db, settings, report18[0] + b"\n%again")
    kw = {"page_no": 1, "image_png": PNG, "prompt": "p", "schema": {}, "step_attempt_id": None}
    rec.generate_json(document_id=first, **kw)
    replay = ReplayClient(db, pack, model="gemini-x", schema_version="model_read/1")
    assert replay.generate_json(document_id=second, **kw) == {"rows": [1]}  # the key ignores the document id
    with db.connect() as c:
        assert c.execute(text("SELECT cache_hit FROM llm_calls")).scalar() is True


def test_replay_miss_raises_and_never_calls_anything(db, settings, report18, tmp_path):
    pack = tmp_path / "empty.jsonl"
    pack.write_text("")
    replay = ReplayClient(db, pack, model="gemini-x", schema_version="model_read/1")
    with pytest.raises(DemoMiss, match="not in the demo pack"):
        replay.generate_json(document_id=_doc(db, settings, report18), page_no=1, image_png=PNG, prompt="p",
                             schema={}, step_attempt_id=None)


def test_replay_still_refuses_unapproved_sources(db, settings, report18, tmp_path):
    pack = tmp_path / "pack.jsonl"
    doc = _doc(db, settings, report18)
    RecordingClient(Inner({"rows": []}), pack).generate_json(document_id=doc, page_no=1, image_png=PNG, prompt="p",
                                                            schema={}, step_attempt_id=None)
    with db.begin() as c:
        c.execute(text("UPDATE documents SET source_ok = false WHERE id = :d"), {"d": doc})
    with pytest.raises(SourceNotApproved):
        ReplayClient(db, pack, model="gemini-x", schema_version="model_read/1").generate_json(
            document_id=doc, page_no=1, image_png=PNG, prompt="p", schema={}, step_attempt_id=None)


def test_replay_miss_dead_letters_with_a_clear_reason(db, settings, report18, tmp_path):
    from careledger.pipeline.extract import handle_extract

    pack = tmp_path / "empty.jsonl"
    pack.write_text("")
    _prepare(db, settings, report18[0])
    from careledger.runner.fencing import StepHandled

    c = claim(db, "t")
    with pytest.raises(StepHandled):
        handle_extract(db, c, data_dir=settings.data_dir,
                       client_factory=lambda e: ReplayClient(e, pack, model="gemini-x", schema_version="model_read/1"))
    with db.connect() as conn:
        row = conn.execute(text("SELECT status, last_error FROM steps WHERE step = 'extract'")).one()
    assert row.status == "dead" and "not in the demo pack" in row.last_error


def test_demo_mode_worker_uses_the_pack_and_needs_no_key(db, tmp_path, monkeypatch):
    from careledger.runner import handlers

    pack = tmp_path / "pack.jsonl"
    pack.write_text("")
    monkeypatch.setenv("CARELEDGER_DEMO", "1")
    monkeypatch.setenv("CARELEDGER_DEMO_PACK", str(pack))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(handlers, "_data_dir", lambda: tmp_path)
    assert isinstance(handlers._gemini_client(db), ReplayClient)


def test_the_pack_key_depends_on_pixels_not_on_png_compression():
    # Linux (Docker) and Windows render identical pixels but compress the PNG differently: the first real Docker
    # run showed a pack keyed by file bytes would miss every page there.
    from careledger.demo.replay import pack_key

    a, b = png_bytes(1), png_bytes(9)
    assert a != b
    assert pack_key(1, a, "p", "m", "s") == pack_key(1, b, "p", "m", "s")


def test_replay_takes_the_model_from_the_pack_not_the_environment(db, settings, report18, tmp_path, monkeypatch):
    doc = _doc(db, settings, report18)
    pack = tmp_path / "pack.jsonl"
    RecordingClient(Inner({"rows": []}), pack).generate_json(
        document_id=doc, page_no=1, image_png=PNG, prompt="p", schema={}, step_attempt_id=None)
    monkeypatch.setenv("GEMINI_MODEL", "something-else")
    replay = ReplayClient(db, pack)
    assert replay.model == "gemini-x"
    assert replay.generate_json(document_id=doc, page_no=1, image_png=PNG, prompt="p", schema={},
                                step_attempt_id=None) == {"rows": []}
