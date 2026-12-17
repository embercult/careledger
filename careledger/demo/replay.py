"""Demo mode (design §5; decision 067): replay real Gemini answers from a committed pack, so the system runs
without a key, on any day, with the answers the model really gave.

A pack is JSON Lines, one recorded read-A answer per line, keyed by the page's content (page number, sha256 of the
page image, prompt hash, model, schema version) and NOT by document id, so it replays into any database. The replay
client keeps every rule of the live one: the approved-source re-check runs first, and every answer is logged in
`llm_calls` (as a cache hit). A miss never falls back to a live call: it raises DemoMiss, which dead-letters the step.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sqlalchemy import insert, select

from careledger import schema as tables
from careledger.llm.gemini import LlmError, SourceNotApproved


class DemoMiss(LlmError):
    """This page was never recorded into the demo pack."""


def pack_key(page_no: int, image_png: bytes, prompt: str, model: str, schema_version: str) -> str:
    parts = [str(page_no), hashlib.sha256(image_png).hexdigest(), hashlib.sha256(prompt.encode()).hexdigest(), model,
             schema_version]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


class RecordingClient:
    """Wraps a live client and appends every answer it returns to the pack (used once, by `demo record`)."""

    def __init__(self, inner, pack_path: Path):
        self.inner, self.pack_path = inner, Path(pack_path)
        self.model, self.schema_version = inner.model, inner.schema_version

    def generate_json(self, *, document_id, page_no: int, image_png: bytes, prompt: str, schema: dict,
                      step_attempt_id) -> dict:
        answer = self.inner.generate_json(document_id=document_id, page_no=page_no, image_png=image_png, prompt=prompt,
                                          schema=schema, step_attempt_id=step_attempt_id)
        key = pack_key(page_no, image_png, prompt, self.model, self.schema_version)
        self.pack_path.parent.mkdir(parents=True, exist_ok=True)
        with self.pack_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"key": key, "model": self.model, "answer": answer}, ensure_ascii=False) + "\n")
        return answer


class ReplayClient:
    def __init__(self, engine, pack_path: Path, *, model: str, schema_version: str = "read_a/1"):
        self.engine, self.model, self.schema_version = engine, model, schema_version
        self.pack: dict[str, dict] = {}
        for line in Path(pack_path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                self.pack[row["key"]] = row["answer"]

    def generate_json(self, *, document_id, page_no: int, image_png: bytes, prompt: str, schema: dict,
                      step_attempt_id) -> dict:
        with self.engine.connect() as c:
            doc = c.execute(select(tables.documents.c.source_ok, tables.documents.c.source)
                            .where(tables.documents.c.id == document_id)).first()
        if doc is None or not doc.source_ok or doc.source not in ("synthetic", "public_dataset"):
            raise SourceNotApproved(f"document {document_id} is not from an approved source")
        answer = self.pack.get(pack_key(page_no, image_png, prompt, self.model, self.schema_version))
        with self.engine.begin() as c:
            c.execute(insert(tables.llm_calls).values(
                step_attempt_id=step_attempt_id, document_id=document_id, page_no=page_no, model=self.model,
                cache_hit=True, outcome="ok" if answer is not None else "demo_miss",
                error=None if answer is not None else "not in the demo pack"))
        if answer is None:
            raise DemoMiss(f"page {page_no} of document {document_id} is not in the demo pack")
        return answer
