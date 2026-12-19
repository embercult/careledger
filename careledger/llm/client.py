"""What every live model-read client shares, whatever the provider (design §5.1).

Order for every call: approved-source re-check → cache → call → map failures to the small taxonomy in
careledger.llm.gemini → cache only complete answers → log the call. Subclasses supply only the call itself.
There is no silent fallback to another model: that would change what the eval measures (decision 040).
"""
from __future__ import annotations

import hashlib
import json
import uuid

from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine

from careledger import schema as tables
from careledger.llm.model_read import SCHEMA_VERSION

APPROVED_SOURCES = ("synthetic", "public_dataset")


class CachedJsonClient:
    """Subclasses implement `_request(image_png, prompt, schema, log) -> dict` and `cache_config() -> dict`.

    `_request` raises the taxonomy's errors and may fill `log` (latency, in_tok, out_tok, finish) as it learns them,
    so a failed call is logged with whatever was known.
    """

    def __init__(self, engine: Engine, *, model: str, schema_version: str = SCHEMA_VERSION):
        self.engine, self.model, self.schema_version = engine, model, schema_version

    def cache_config(self) -> dict:
        raise NotImplementedError

    def _request(self, image_png: bytes, prompt: str, schema: dict, log: dict) -> dict:
        raise NotImplementedError

    def _cache_key(self, document_id, page_no, image_png: bytes, prompt: str) -> str:
        parts = [str(document_id), str(page_no), hashlib.sha256(image_png).hexdigest(), self.model,
                 hashlib.sha256(prompt.encode()).hexdigest(), self.schema_version,
                 json.dumps(self.cache_config(), sort_keys=True)]
        return hashlib.sha256("|".join(parts).encode()).hexdigest()

    def _log(self, *, document_id, page_no, step_attempt_id, cache_hit, outcome, latency=None, in_tok=None,
             out_tok=None, finish=None, error=None) -> None:
        with self.engine.begin() as c:
            c.execute(insert(tables.llm_calls).values(
                step_attempt_id=step_attempt_id, document_id=document_id, page_no=page_no, model=self.model,
                cache_hit=cache_hit, latency_s=latency, input_tokens=in_tok, output_tokens=out_tok,
                finish_reason=finish, outcome=outcome, error=error))

    def generate_json(self, *, document_id: uuid.UUID, page_no: int, image_png: bytes, prompt: str, schema: dict,
                      step_attempt_id: int | None) -> dict:
        from careledger.llm.gemini import LlmError, SourceNotApproved

        with self.engine.connect() as c:
            doc = c.execute(select(tables.documents.c.source_ok, tables.documents.c.source)
                            .where(tables.documents.c.id == document_id)).first()
        if doc is None or not doc.source_ok or doc.source not in APPROVED_SOURCES:
            raise SourceNotApproved(f"document {document_id} is not from an approved source")

        key = self._cache_key(document_id, page_no, image_png, prompt)
        with self.engine.connect() as c:
            cached = c.execute(select(tables.llm_cache.c.response).where(tables.llm_cache.c.key == key)).scalar()
        log = dict(document_id=document_id, page_no=page_no, step_attempt_id=step_attempt_id)
        if cached is not None:
            self._log(**log, cache_hit=True, outcome="ok")
            return cached
        try:
            data = self._request(image_png, prompt, schema, log)
        except LlmError as exc:
            self._log(**log, cache_hit=False, outcome=exc.outcome, error=str(exc)[:500])
            raise
        with self.engine.begin() as c:
            c.execute(pg_insert(tables.llm_cache).values(key=key, document_id=document_id, response=data, model=self.model)
                      .on_conflict_do_nothing(index_elements=["key"]))
        self._log(**log, cache_hit=False, outcome="ok")
        return data
