"""Review, patient, timeline and doctor-brief routes (all require login)."""
from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select

from careledger import review, schema
from careledger.api import models as m


class VerifyBody(BaseModel):
    version: int
    value: str | None = None
    unit: str | None = None
    confirm: bool = False  # a correction outside the plausible range, confirmed by the caregiver
    keep_previous: bool = False  # an amendment's value that is a separate test: keep the earlier one too
    collection_date: date | None = None  # decision 077: confirm or enter the report's collection date once


class VersionBody(BaseModel):
    version: int


class RejectBody(BaseModel):
    version: int
    reason: Literal["not_a_test_result", "duplicate_row", "unreadable", "other"]


class DismissBody(BaseModel):
    reason: str


class GroupingBody(BaseModel):
    same: bool


class PatientBody(BaseModel):
    patient_id: int


def make_router(engine, settings, current_user) -> APIRouter:
    router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])
    anchor = Path(settings.data_dir) / "audit_anchor"

    def _call(fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except review.Conflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except review.NotFound as exc:
            raise HTTPException(404, f"not found: {exc}") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.get("/review/next", response_model=m.ReviewItem | None)
    def next_item():
        return review.next_item(engine)

    @router.get("/values/{value_id}", response_model=m.ValueView)
    def get_value(value_id: uuid.UUID):
        with engine.connect() as c:
            return _call(review.value_view, c, value_id)

    @router.post("/values/{value_id}/verify", response_model=m.VerifyResult)
    def verify(value_id: uuid.UUID, body: VerifyBody, user: dict = Depends(current_user)):
        return _call(review.verify, engine, value_id, user["id"], version=body.version, value=body.value,
                     unit=body.unit, confirm=body.confirm, keep_previous=body.keep_previous,
                     collection_date=body.collection_date, anchor=anchor)

    @router.post("/values/{value_id}/reopen", response_model=m.ReopenResult)
    def reopen(value_id: uuid.UUID, body: VersionBody, user: dict = Depends(current_user)):
        return _call(review.reopen, engine, value_id, user["id"], version=body.version, anchor=anchor)

    @router.post("/reports/{report_id}/not-ours", response_model=m.NotOursResult)
    def not_ours(report_id: uuid.UUID, user: dict = Depends(current_user)):
        return _call(review.reject_report, engine, report_id, user["id"], anchor=anchor)

    @router.post("/values/{value_id}/reject", response_model=m.RejectResult)
    def reject(value_id: uuid.UUID, body: RejectBody, user: dict = Depends(current_user)):
        return _call(review.reject, engine, value_id, user["id"], version=body.version, reason=body.reason, anchor=anchor)

    @router.post("/review/{item_id}/dismiss", response_model=m.DismissResult)
    def dismiss(item_id: int, body: DismissBody, user: dict = Depends(current_user)):
        return _call(review.dismiss, engine, item_id, user["id"], reason=body.reason, anchor=anchor)

    @router.post("/review/{item_id}/grouping", response_model=m.GroupingResult)
    def answer_grouping(item_id: int, body: GroupingBody, user: dict = Depends(current_user)):
        return _call(review.answer_grouping, engine, item_id, same=body.same, user_id=user["id"], anchor=anchor)

    @router.get("/pages/{page_id}/image", response_class=FileResponse,
                responses={200: {"content": {"image/png": {"schema": {"type": "string", "format": "binary"}}}}})
    def page_image(page_id: int):
        with engine.connect() as c:
            ref = c.execute(select(schema.pages.c.image_ref).where(schema.pages.c.id == page_id)).scalar()
        if ref is None:
            raise HTTPException(404, "no such page")
        return FileResponse(Path(settings.data_dir) / ref, media_type="image/png")

    @router.get("/documents/{document_id}/trace", response_model=m.Trace)
    def trace(document_id: uuid.UUID):
        from careledger.trace import NotFound as TraceNotFound, document_trace

        try:
            return document_trace(engine, document_id)
        except TraceNotFound as exc:
            raise HTTPException(404, "no such document") from exc

    @router.get("/patients", response_model=list[m.Patient])
    def patients():
        with engine.connect() as c:
            return [{"id": x.id, "display_name": x.display_name, "sex": x.sex, "birth_year": x.birth_year}
                    for x in c.execute(select(schema.patients).order_by(schema.patients.c.id))]

    @router.post("/reports/{report_id}/patient", response_model=m.AssignResult)
    def assign(report_id: uuid.UUID, body: PatientBody, user: dict = Depends(current_user)):
        return _call(review.assign_patient, engine, report_id, body.patient_id, user["id"], anchor=anchor)

    @router.get("/patients/{patient_id}/timeline", response_model=list[m.TimelinePoint])
    def timeline(patient_id: int):
        return review.timeline(engine, patient_id)

    @router.get("/patients/{patient_id}/brief", response_model=m.Brief)
    def brief(patient_id: int):
        return _call(review.doctor_brief, engine, patient_id)

    return router
