import json

from careledger.sources.manifest import load_manifest, mark_checked

ENTRY = {"file": "eka_002.png", "dataset_index": 2, "sha256": "ab" * 32, "document_type": "Lab-report",
         "pii_checked": False, "pii_notes": ""}


def test_load_keyed_by_sha256(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps([ENTRY]), encoding="utf-8")
    m = load_manifest(p)
    assert list(m) == ["ab" * 32] and m["ab" * 32].file == "eka_002.png" and m["ab" * 32].pii_checked is False


def test_mark_checked_persists(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps([ENTRY]), encoding="utf-8")
    mark_checked(p, "eka_002.png", "no names, no ids")
    e = load_manifest(p)["ab" * 32]
    assert e.pii_checked is True and e.pii_notes == "no names, no ids"


def test_missing_manifest_is_empty(tmp_path):
    assert load_manifest(tmp_path / "none.json") == {}
