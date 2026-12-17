import uuid

from sqlalchemy import insert

from careledger import schema


def make_document(engine) -> uuid.UUID:
    doc_id = uuid.uuid4()
    with engine.begin() as c:
        c.execute(insert(schema.documents).values(id=doc_id, channel="upload", sha256=uuid.uuid4().hex * 2,
                                                  source="synthetic", source_ok=True, status="received"))
    return doc_id
