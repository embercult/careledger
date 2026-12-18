"""Step 6 resilience demos: each scenario runs the real pipeline and returns what happened."""
from careledger.demo import scenarios


def test_kill_worker_scenario_resumes_after_lease(db, settings, db_url):
    out = scenarios.kill_worker(db, settings, database_url=db_url, lease_seconds=2)
    assert out["killed_pid"] and out["step"] == "words"
    assert [a["outcome"] for a in out["attempts"]] == ["lease_lost", "ok"]
    assert out["attempts"][0]["worker"].endswith(f":{out['killed_pid']}")  # the killed child really held it
    assert out["attempts"][1]["worker"] == "demo"
    assert out["zombie_commit_rejected"] is True


def test_quota_scenario_defers_without_spending_attempts(db, settings):
    out = scenarios.quota_wait(db, settings)
    assert out["deferred_for_s"] > 0 and out["attempts_after_deferral"] == 0
    assert out["final_status"] == "done" and out["report_values"] > 0


def test_misaligned_value_is_caught(db, settings):
    out = scenarios.misaligned(db, settings)
    assert out["status"] == "needs_review" and "not_same_row" in out["reasons"]
    assert out["claimed"] != out["printed"]


def test_a_resent_report_is_linked_and_not_shown_twice(db, settings):
    out = scenarios.resent(db, settings)
    assert out["resent_of"] == out["original_report"] and out["already_shown"] == out["values"] > 0
