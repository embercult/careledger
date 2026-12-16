"""Spike: fetch EkaCare's MIT-licensed medical-records parsing validation set and keep 10 lab-report images.

Images go to data/raw/eka/ (git-ignored, never committed). Committed outputs carry no images:
- spike/out/eka_type_counts.json  — document_type -> count over the whole set
- spike/out/eka_manifest.json     — per saved image: file, sha256, document_type, pii_checked (false until
                                    the author checks it by eye), pii_notes
Requires HF_TOKEN in .env and the dataset terms accepted on Hugging Face.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

DATASET = "ekacare/medical_records_parsing_validation_set"
KEEP = 10
RAW = Path("data/raw/eka")
OUT = Path("spike/out")


def is_lab_report(document_type: str) -> bool:
    t = (document_type or "").lower()
    return "prescription" not in t and ("lab" in t or "report" in t)


def main() -> None:
    load_dotenv()
    token = os.environ.get("HF_TOKEN")
    if not token:
        sys.exit("HF_TOKEN missing in .env (see .env.example).")
    from datasets import load_dataset

    ds = load_dataset(DATASET, split="test", token=token)
    counts = Counter(row["document_type"] for row in ds)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "eka_type_counts.json").write_text(json.dumps(dict(counts), indent=2), encoding="utf-8")
    print("document types:", dict(counts))

    RAW.mkdir(parents=True, exist_ok=True)
    manifest = []
    for index, row in enumerate(ds):
        if len(manifest) == KEEP:
            break
        if not is_lab_report(row["document_type"]):
            continue
        path = RAW / f"eka_{index:03d}.png"
        row["image"].convert("RGB").save(path)
        manifest.append({
            "file": path.name,
            "dataset_index": index,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "document_type": row["document_type"],
            "pii_checked": False,
            "pii_notes": "",
        })
    (OUT / "eka_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"saved {len(manifest)} lab-report images to {RAW}")


if __name__ == "__main__":
    main()
