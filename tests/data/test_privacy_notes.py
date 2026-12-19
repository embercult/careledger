import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_privacy_notes_hold_no_identifiers():
    """A privacy note says what it found, never the identifier itself (an order number, a phone, an ID)."""
    for f in ("data/eka_manifest.json", "data/eval/eka_labels.json"):
        for item in json.loads((ROOT / f).read_text(encoding="utf-8")):
            assert not re.search(r"\d{6,}", item.get("pii_notes") or ""), (f, item.get("file"))
