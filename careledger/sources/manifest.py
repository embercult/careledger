"""The EkaCare manifest: SHA-256 of each fetched validation-set image and its residual-PII check.

Only entries with pii_checked=true may become approved documents (design §3, decision 026).
The manifest is committed (hashes and notes only); the images stay in git-ignored data/raw/.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

MANIFEST_PATH = Path("data/eka_manifest.json")


@dataclass(frozen=True)
class ManifestEntry:
    file: str
    dataset_index: int
    sha256: str
    document_type: str
    pii_checked: bool
    pii_notes: str


def _read(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _write(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_manifest(path: Path = MANIFEST_PATH) -> dict[str, ManifestEntry]:
    return {e["sha256"]: ManifestEntry(**e) for e in _read(path)}


def add_entries(path: Path, entries: list[ManifestEntry]) -> None:
    """Append new entries; existing ones (same sha256) keep their PII-check state."""
    current = _read(path)
    known = {e["sha256"] for e in current}
    current += [asdict(e) for e in entries if e.sha256 not in known]
    _write(path, current)


def mark_checked(path: Path, file: str, notes: str) -> None:
    entries = _read(path)
    hits = [e for e in entries if e["file"] == file]
    if not hits:
        raise KeyError(f"{file} is not in {path}")
    for e in hits:
        e["pii_checked"], e["pii_notes"] = True, notes
    _write(path, entries)
