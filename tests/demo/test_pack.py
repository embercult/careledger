from sqlalchemy import text

from careledger.demo.pack import demo_files, load, record
from careledger.demo.replay import ReplayClient
from careledger.devseed import GroundTruthClient


def test_recorded_pack_replays_the_demo_files_into_an_empty_database(db, settings, tmp_path):
    files = demo_files(tmp_path / "files", settings.qr_secret, only=["basic_1", "two_reports"])
    pack = tmp_path / "pack.jsonl"
    record(db, settings, files, pack, client_factory=lambda e, truths: GroundTruthClient(e, truths))
    assert pack.read_text().count("\n") >= 2
    with db.begin() as c:  # an empty database, as on a fresh demo machine (bypassing the audit trigger, as conftest does)
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(text("TRUNCATE documents, pages, words, reports, report_pages, report_values, review_queue, steps, "
                       "step_attempts, llm_calls, llm_cache, audit_events, layouts CASCADE"))
    load(db, settings, files, client=ReplayClient(db, pack, model="ground-truth", schema_version="model_read/2"))
    with db.connect() as c:
        report_values = c.execute(text("SELECT count(*) FROM report_values")).scalar()
        misses = c.execute(text("SELECT count(*) FROM llm_calls WHERE outcome = 'demo_miss'")).scalar()
    assert report_values > 0 and misses == 0


def _empty(db):
    with db.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(text("TRUNCATE documents, pages, words, reports, report_pages, report_values, review_queue, steps, "
                       "step_attempts, llm_calls, llm_cache, audit_events, layouts CASCADE"))


class CountingClient(GroundTruthClient):
    calls = 0

    def generate_json(self, **kw):
        CountingClient.calls += 1
        return super().generate_json(**kw)


def test_record_resumes_without_calling_for_recorded_pages(db, settings, tmp_path):
    files = demo_files(tmp_path / "files", settings.qr_secret, only=["basic_1"])
    pack = tmp_path / "pack.jsonl"
    record(db, settings, files, pack, client_factory=lambda e, truths: GroundTruthClient(e, truths))
    pack.replace(pack.with_suffix(".recording"))  # as if the last recording stopped after its answers were written
    _empty(db)  # `demo record` always starts on a fresh database
    CountingClient.calls = 0
    record(db, settings, files, pack, client_factory=lambda e, truths: CountingClient(e, truths))
    assert CountingClient.calls == 0
    assert pack.exists() and not pack.with_suffix(".recording").exists()


def test_record_reports_progress_for_each_file(db, settings, tmp_path):
    files = demo_files(tmp_path / "files", settings.qr_secret, only=["basic_1"])
    lines: list[str] = []
    record(db, settings, files, tmp_path / "pack.jsonl",
           client_factory=lambda e, truths: GroundTruthClient(e, truths), progress=lines.append)
    assert any(line.startswith("basic_1: ") and "done" in line for line in lines)


def test_load_refuses_when_the_pack_does_not_match_the_files(db, settings, tmp_path):
    import pytest

    from careledger.demo.pack import IncompleteRecording

    pack = tmp_path / "pack.jsonl"
    record(db, settings, demo_files(tmp_path / "files", settings.qr_secret, only=["basic_1"]), pack,
           client_factory=lambda e, truths: GroundTruthClient(e, truths))
    other = demo_files(tmp_path / "files", settings.qr_secret, only=["basic_2"])
    with pytest.raises(IncompleteRecording, match="does not match the demo files"):
        load(db, settings, other, client=ReplayClient(db, pack, schema_version="model_read/2"))


def test_recording_model_ignores_the_environment(monkeypatch):
    from careledger.demo.__main__ import recording_model

    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    assert recording_model(None) == "gemini-3.5-flash-lite"
    assert recording_model("gemini-3.8-flash") == "gemini-3.8-flash"


def test_demo_photo_is_an_approved_source_and_routes_to_review(db, settings, tmp_path):
    from careledger.sources.guard import SourceGuard

    (photo,) = demo_files(tmp_path / "files", settings.qr_secret, only=["photo"])
    assert photo.path.suffix == ".png"
    verdict = SourceGuard(settings.qr_secret, {}).check(photo.path.read_bytes(), "image/png")
    assert verdict.approved, verdict
    pack = tmp_path / "pack.jsonl"
    record(db, settings, [photo], pack, client_factory=lambda e, truths: GroundTruthClient(e, truths))
    with db.connect() as c:
        rows = c.execute(text("SELECT v.status, p.word_source FROM report_values v JOIN pages p ON p.id = v.page_id")).all()
    assert rows and {r.word_source for r in rows} == {"ocr"} and {r.status for r in rows} == {"needs_review"}


def test_committed_demo_pack_has_one_model_and_schema():
    """The committed demo/pack.jsonl must never mix models, or ReplayClient fails on a fresh clone."""
    import json
    from pathlib import Path

    rows = [json.loads(line) for line in Path("demo/pack.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert rows, "demo/pack.jsonl is empty"
    assert len({r.get("model") for r in rows}) == 1
    assert len({r.get("schema_version") for r in rows}) == 1


def test_record_drops_stale_rows_from_another_model(db, settings, tmp_path):
    import json

    files = demo_files(tmp_path / "files", settings.qr_secret, only=["basic_1"])
    pack = tmp_path / "pack.jsonl"
    pack.with_suffix(".recording").write_text(
        json.dumps({"key": "stale", "model": "old-model", "schema_version": "model_read/1", "answer": {}}) + "\n",
        encoding="utf-8",
    )
    record(db, settings, files, pack, client_factory=lambda e, truths: GroundTruthClient(e, truths))
    client = ReplayClient(db, pack)
    assert client.model == "ground-truth"
