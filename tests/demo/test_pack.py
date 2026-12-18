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
    load(db, settings, files, client=ReplayClient(db, pack, model="ground-truth", schema_version="model_read/1"))
    with db.connect() as c:
        report_values = c.execute(text("SELECT count(*) FROM report_values")).scalar()
        misses = c.execute(text("SELECT count(*) FROM llm_calls WHERE outcome = 'demo_miss'")).scalar()
    assert report_values > 0 and misses == 0
