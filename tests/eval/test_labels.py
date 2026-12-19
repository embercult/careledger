import json
from pathlib import Path

from careledger.sources.manifest import load_manifest

LABELS = json.loads(Path("data/eval/eka_labels.json").read_text(encoding="utf-8"))


def test_label_schema():
    for x in LABELS:
        assert {"file", "usable", "capture", "pii_ok", "pii_notes", "rows", "labeller"} <= set(x), x["file"]
        assert x["capture"] in ("digital", "photo")
        for r in x["rows"]:
            assert {"label", "value", "unit", "range", "flag"} == set(r), (x["file"], r)
            assert r["label"] and r["value"], (x["file"], r)


def test_every_usable_label_is_pii_checked_in_the_manifest():
    checked = {e.file for e in load_manifest().values() if e.pii_checked}
    for x in LABELS:
        assert (x["file"] in checked) == bool(x["pii_ok"]), x["file"]


def test_at_least_30_usable_images():
    assert sum(1 for x in LABELS if x["usable"] and x["pii_ok"]) >= 30


def test_real_image_labels_have_dates_or_none():
    from datetime import date

    for x in [x for x in LABELS if x["usable"] and x["pii_ok"]]:
        printed = x.get("collection_date")
        assert printed == "none printed" or date.fromisoformat(printed), x["file"]
        assert "AI" in x["collection_date_labeller"]
