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

    def generate_json(self, *, document_id, page_no: int, image_png: bytes, prompt: str, schema: dict,
                      step_attempt_id) -> dict:
        key = pack_key(page_no, image_png, prompt, self.model, self.schema_version)
        try:
            answer = self.inner.generate_json(document_id=document_id, page_no=page_no, image_png=image_png,
                                              prompt=prompt, schema=schema, step_attempt_id=step_attempt_id)
        except (Blocked, Truncated, BadJson) as exc:  # an unreadable answer replays as unreadable, retry and all
            self._write({"key": key, "model": self.model, "error": type(exc).__name__, "message": str(exc)})
            raise
        self._write({"key": key, "model": self.model, "answer": answer})
        return answer

    def _write(self, row: dict) -> None:
        self.pack_path.parent.mkdir(parents=True, exist_ok=True)
        with self.pack_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


class ReplayClient:
    def __init__(self, engine, pack_path: Path, *, model: str, schema_version: str = "model_read/1"):
        self.engine, self.model, self.schema_version = engine, model, schema_version
        self.pack_path, self.pack = Path(pack_path), {}
        if self.pack_path.exists():  # a missing pack is a miss on every page, never a crash or a live call
            for line in self.pack_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    self.pack[row["key"]] = row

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
        if "error" in row:
            raise {"Blocked": Blocked, "Truncated": Truncated, "BadJson": BadJson}[row["error"]](row["message"])
        return row["answer"]
