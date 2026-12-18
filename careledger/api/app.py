"""FastAPI app: session login for the two seeded users, uploads, document list."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from starlette.middleware.sessions import SessionMiddleware

from careledger import schema
from careledger.api import models as m
from careledger.api.upload_gate import UploadGate
from careledger.db import make_engine
from careledger.intake import MAX_UPLOAD_BYTES, ingest, precheck
from careledger.settings import Settings, load_settings
from careledger.sources.guard import SourceGuard
from careledger.sources.manifest import ManifestEntry, load_manifest
from careledger.users import verify_login


UI_DIST = Path(__file__).resolve().parents[2] / "ui" / "dist"


class Login(BaseModel):
    name: str
    password: str


def create_app(settings: Settings | None = None, manifest: dict[str, ManifestEntry] | None = None) -> FastAPI:
    settings = settings or load_settings()
    engine = make_engine(settings.database_url)
    guard = SourceGuard(settings.qr_secret, load_manifest() if manifest is None else manifest)
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        engine.dispose()

    app = FastAPI(title="CareLedger", lifespan=lifespan)
    app.add_middleware(UploadGate)  # added first = runs inside the session middleware
    app.add_middleware(SessionMiddleware, secret_key=settings.session_secret, same_site="strict",
                       https_only=False, max_age=12 * 3600)

    def current_user(request: Request) -> dict:
        uid = request.session.get("user_id")
        if uid is None:
            raise HTTPException(401, "login required")
        with engine.connect() as c:
            row = c.execute(select(schema.users.c.id, schema.users.c.name).where(schema.users.c.id == uid)).first()
        if row is None:
            request.session.clear()
            raise HTTPException(401, "login required")
        return {"id": row.id, "name": row.name}

    @app.post("/api/login", response_model=m.Me)
    def login(body: Login, request: Request):
        uid = verify_login(engine, body.name, body.password)
        if uid is None:
            raise HTTPException(401, "wrong name or password")
        request.session.clear()
        request.session["user_id"] = uid
        return {"user": {"id": uid, "name": body.name}}

    @app.post("/api/logout", response_model=m.Ok)
    def logout(request: Request):
        request.session.clear()
        return {"ok": True}

    @app.get("/api/me", response_model=m.Me)
    def me(user: dict = Depends(current_user)):
        return {"user": user}

    @app.post("/api/documents", status_code=201, response_model=m.UploadResult,
              responses={422: {"model": m.UploadResult}, 400: {"model": m.Refused}, 413: {"model": m.Refused}})
    def upload(file: UploadFile, user: dict = Depends(current_user)):
        # Sync on purpose: FastAPI runs it in a worker thread, so rendering pages for the guard does not
        # block other requests. PDFium use is serialised by careledger.pdf.PDFIUM_LOCK.
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        reason = precheck(data)
        if reason:
            return JSONResponse({"reason": reason}, status_code=400)
        result = ingest(engine, settings, guard, data=data, filename=file.filename or "", mime=file.content_type or "",
                        channel="upload", channel_message_id=None, family_phone=None, user_id=user["id"])
        body = {"document_id": str(result.document_id), "status": result.status,
                "repeat_of": str(result.repeat_of) if result.repeat_of else None, "reason": result.reason}
        return JSONResponse(body, status_code=422 if result.status == "rejected" else 201)

    from careledger.api.review_routes import make_router

    app.include_router(make_router(engine, settings, current_user))
    from careledger.whatsapp.webhook import make_router as whatsapp_router

    app.include_router(whatsapp_router(engine, settings))  # signed by Meta, not a login session

    @app.get("/api/documents", response_model=list[m.DocumentRow])
    def list_documents(user: dict = Depends(current_user)):
        d, u = schema.documents, schema.users
        with engine.connect() as c:
            s = schema.family_phones
            rows = c.execute(select(d.c.id, d.c.status, d.c.source, d.c.reject_reason, d.c.repeat_of,
                                    d.c.received_at, u.c.name.label("uploaded_by"), d.c.channel,
                                    s.c.label.label("phone_label"))
                             .select_from(d.outerjoin(u, d.c.uploaded_by == u.c.id)
                                          .outerjoin(s, (d.c.channel == "whatsapp") & (s.c.phone == d.c.family_phone)))
                             .order_by(d.c.received_at.desc(), d.c.id.desc()).limit(200)).all()
            st = schema.steps
            waits = dict(c.execute(select(st.c.document_id, func.min(st.c.run_after)).where(
                st.c.document_id.in_([r.id for r in rows]), st.c.status == "queued",
                st.c.last_error.like("quota wait until%")).group_by(st.c.document_id)).all()) if rows else {}
            reps = c.execute(select(schema.reports.c.document_id, schema.reports.c.resent_of, schema.reports.c.amends)
                             .where(schema.reports.c.document_id.in_([r.id for r in rows]))).all() if rows else []
        by_doc: dict = {}
        for x in reps:
            by_doc.setdefault(x.document_id, []).append(x)
        return [{"id": str(r.id), "status": r.status, "source": r.source, "reject_reason": r.reject_reason,
                 "repeat_of": str(r.repeat_of) if r.repeat_of else None,
                 "received_at": r.received_at.isoformat(), "uploaded_by": r.uploaded_by,
                 "reports_note": _reports_note(by_doc.get(r.id, [])), "channel": r.channel,
                 # a family member's label (never the phone number) for WhatsApp; the uploader for the web
                 "sent_by": (r.phone_label or "a family phone") if r.channel == "whatsapp" else r.uploaded_by,
                 "waiting_until": waits[r.id].isoformat() if r.id in waits else None}
                for r in rows]

    _mount_ui(app)
    return app


def _reports_note(reports) -> str | None:
    """What step 5 did with this file's reports, in plain words for the Inbox."""
    if reports and all(x.resent_of for x in reports):
        return "same report as an earlier upload; its values are not repeated"
    if any(x.amends for x in reports):
        return "amends an earlier report; changed values need a check"
    if len(reports) > 1:
        return f"{len(reports)} reports in this file"
    return None


def _mount_ui(app: FastAPI) -> None:
    """Serve the built UI (ui/dist) with an SPA fallback, if it has been built. /api paths are never shadowed."""
    from fastapi.responses import FileResponse as _File

    index = UI_DIST / "index.html"
    if not index.exists():
        return
    root = UI_DIST.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/") or path == "api":
            raise HTTPException(404, "not found")
        candidate = (root / path).resolve()
        if path and candidate.is_file() and root in candidate.parents:
            return _File(candidate)
        return _File(index)
