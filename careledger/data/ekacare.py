"""Fetch EkaCare validation-set lab-report images (MIT, gated on Hugging Face) and record them in the
manifest with pii_checked=false. Images go to git-ignored data/raw/eka/; only hashes are committed.

    python -m careledger.data.ekacare fetch [--limit N]
    python -m careledger.data.ekacare mark eka_007.png "what was checked"
"""
from __future__ import annotations

import argparse
import hashlib
import os
from io import BytesIO
from pathlib import Path

from careledger.sources.manifest import MANIFEST_PATH, ManifestEntry, add_entries, mark_checked

DATASET = "ekacare/medical_records_parsing_validation_set"
OUT_DIR = Path("data/raw/eka")


def is_lab_report(document_type: str) -> bool:
    t = (document_type or "").lower()
    return "prescription" not in t and ("lab" in t or "report" in t)


def fetch_lab_reports(out_dir: Path = OUT_DIR, manifest_path: Path = MANIFEST_PATH, limit: int | None = None) -> int:
    from datasets import load_dataset
    from dotenv import load_dotenv

    load_dotenv(Path(".env"))
    ds = load_dataset(DATASET, split="test", token=os.environ.get("HF_TOKEN"))
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for i, rec in enumerate(ds):
        doc_type = str(rec.get("document_type", ""))
        if not is_lab_report(doc_type):
            continue
        buf = BytesIO()
        rec["image"].save(buf, format="PNG")
        data = buf.getvalue()
        name = f"eka_{i:03d}.png"
        (out_dir / name).write_bytes(data)
        entries.append(ManifestEntry(name, i, hashlib.sha256(data).hexdigest(), doc_type, False, ""))
        if limit is not None and len(entries) >= limit:
            break
    add_entries(manifest_path, entries)
    return len(entries)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--limit", type=int)
    m = sub.add_parser("mark")
    m.add_argument("file")
    m.add_argument("notes")
    args = ap.parse_args(argv)
    if args.cmd == "fetch":
        print(fetch_lab_reports(limit=args.limit), "lab-report images fetched")
    else:
        mark_checked(MANIFEST_PATH, args.file, args.notes)
        print("marked", args.file)


if __name__ == "__main__":
    main()
