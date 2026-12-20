"""Demo mode (design §5; decision 067): replay real Gemini answers from a committed pack, so the system runs
without a key, on any day, with the answers the model really gave.

A pack is JSON Lines, one recorded read-A answer per line, keyed by the page's content (page number, sha256 of the
page's pixels, prompt hash, model, schema version) and NOT by document id, so it replays into any database. The replay
client keeps every rule of the live one: the approved-source re-check runs first, and every answer is logged in
`llm_calls` (as a cache hit). A miss never falls back to a live call: it raises DemoMiss, which dead-letters the step.
"""
from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path

from PIL import Image
from sqlalchemy import insert, select

from careledger import schema as tables
from careledger.llm.model_read import SCHEMA_VERSION
from careledger.llm.gemini import (
    BadJson,
    Blocked,
    DemoMiss,
    SourceNotApproved,
    Truncated,
)


def pixel_hash(image_png: bytes) -> str:
    """Hash of what the page looks like, not of the file: Linux and Windows render the same pixels but compress the
    PNG differently, and a pack recorded on one must replay on the other."""
    with Image.open(BytesIO(image_png)) as im:
        rgb = im.convert("RGB")
        return hashlib.sha256(f"{rgb.width}x{rgb.height}|".encode() + rgb.tobytes()).hexdigest()


def pack_key(page_no: int, image_png: bytes, prompt: str, model: str, schema_version: str) -> str:
    parts = [str(page_no), pixel_hash(image_png), hashlib.sha256(prompt.encode()).hexdigest(), model,
             schema_version]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


class RecordingClient:
    """Wraps a live client and appends every answer it returns to the pack (used once, by `demo record`)."""

    def __init__(self, inner, pack_path: Path):
        self.inner, self.pack_path = inner, Path(pack_path)
        self.model, self.schema_version = inner.model, inner.schema_version
        # answers already recorded by an earlier, unfinished recording on the same model/schema: never asked for again
        existing = _read_pack(self.pack_path)
        self.recorded = {k: r for k, r in existing.items()
                         if r.get("model") == self.model and r.get("schema_version") == self.schema_version}
        if self.pack_path.exists() and len(self.recorded) != len(existing):
            # Drop stale rows from another model/schema so the finished pack never mixes models.
            self.pack_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in self.recorded.values()),
                                      encoding="utf-8")

    def generate_json(self, *, document_id, page_no: int, image_png: bytes, prompt: str, schema: dict,
                      step_attempt_id) -> dict:
        key = pack_key(page_no, image_png, prompt, self.model, self.schema_version)
        if key in self.recorded:
            return _answer(self.recorded[key])
        try:
            answer = self.inner.generate_json(document_id=document_id, page_no=page_no, image_png=image_png,
                                              prompt=prompt, schema=schema, step_attempt_id=step_attempt_id)
        except (Blocked, Truncated, BadJson) as exc:  # an unreadable answer replays as unreadable, retry and all
            self._write({"key": key, "model": self.model, "schema_version": self.schema_version,
                         "error": type(exc).__name__, "message": str(exc)})
            raise
        self._write({"key": key, "model": self.model, "schema_version": self.schema_version, "answer": answer})
        return answer

    def _write(self, row: dict) -> None:
        self.pack_path.parent.mkdir(parents=True, exist_ok=True)
        with self.pack_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _read_pack(path: Path) -> dict:
    rows = {}
    if path.exists():  # a missing pack is a miss on every page, never a crash or a live call
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                rows[row["key"]] = row
    return rows


def _answer(row: dict) -> dict:
    if "error" in row:
        raise {"Blocked": Blocked, "Truncated": Truncated, "BadJson": BadJson}[row["error"]](row["message"])
    return row["answer"]


class ReplayClient:
    """The model is the pack's own, not the environment's: a pack recorded on one model replays as that model."""

    def __init__(self, engine, pack_path: Path, *, model: str | None = None, schema_version: str | None = None):
        self.engine, self.pack_path = engine, Path(pack_path)
        self.pack = _read_pack(self.pack_path)
        models = {r.get("model") for r in self.pack.values()}
        if model is None and len(models) > 1:
            raise ValueError(f"the demo pack mixes models: {sorted(m or '?' for m in models)}")
        self.model = model or next(iter(models), None) or "none"
        versions = {r.get("schema_version") for r in self.pack.values()} - {None}
        self.schema_version = schema_version or next(iter(versions), None) or SCHEMA_VERSION

    def generate_json(self, *, document_id, page_no: int, image_png: bytes, prompt: str, schema: dict,
                      step_attempt_id) -> dict:
        with self.engine.connect() as c:
            doc = c.execute(select(tables.documents.c.source_ok, tables.documents.c.source)
                            .where(tables.documents.c.id == document_id)).first()
        if doc is None or not doc.source_ok or doc.source not in ("synthetic", "public_dataset"):
            raise SourceNotApproved(f"document {document_id} is not from an approved source")
        row = self.pack.get(pack_key(page_no, image_png, prompt, self.model, self.schema_version))
        why = (None if row is not None else "not in the demo pack" if self.pack_path.exists()
               else f"demo pack not recorded ({self.pack_path})")
        with self.engine.begin() as c:
            c.execute(insert(tables.llm_calls).values(
                step_attempt_id=step_attempt_id, document_id=document_id, page_no=page_no, model=self.model,
                cache_hit=True, outcome="demo_miss" if row is None else ("ok" if "answer" in row else "replayed_error"),
                error=why or row.get("error")))
        if row is None:
            raise DemoMiss(f"page {page_no} of document {document_id}: {why}")
        return _answer(row)
