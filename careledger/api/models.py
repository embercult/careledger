"""Response models: they give the OpenAPI schema real types, from which the UI's TypeScript types are generated."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


class User(BaseModel):
    id: int
    name: str


class Me(BaseModel):
    user: User


class Ok(BaseModel):
    ok: bool


class UploadResult(BaseModel):
    document_id: str
    status: str
    repeat_of: str | None
    reason: str | None


class Refused(BaseModel):
    reason: Literal["empty_file", "too_large", "unsupported_type"]


class DocumentRow(BaseModel):
    id: str
    status: str
    source: str
    reject_reason: str | None
    repeat_of: str | None
    received_at: str
    uploaded_by: str | None
    reports_note: str | None = None
    channel: str = "upload"
    sent_by: str | None = None  # "WhatsApp · Mum" label or the uploader; never a phone number
    waiting_until: str | None = None  # a quota wait: when the model's free quota returns


class RowWord(BaseModel):
    id: str
    text: str
    box: list[float]


class ValueView(BaseModel):
    id: str
    report_id: str
    page_id: int
    page_no: int
    page_image_url: str
    page_width_px: int
    page_height_px: int
    label_raw: str
    label_text: str | None
    value_raw: str
    unit_raw: str | None
    unit_text: str | None
    range_raw: str | None
    flag_raw: str | None
    bbox: list[float] | None
    cited_word_ids: list[str]
    row_words: list[RowWord]
    gates: dict[str, Any]
    status: str
    version: int
    printed_times: int = 1  # the same test name printed this many times on the page
    has_highlight: bool = True  # core promise: values with no highlighted words on the page cannot be verified
    collection_date: str | None = None
    needs_collection_date: bool = False  # decision 077: ask once per report when missing or ungrounded


class PageRef(BaseModel):
    page_id: int
    page_image_url: str
    page_width_px: int
    page_height_px: int


class ReviewItem(BaseModel):
    item_id: int
    kind: Literal["value", "patient", "unreadable_page", "grouping"]
    reason: str
    report_id: str | None
    report_value: ValueView | None = None
    page: PageRef | None = None
    other_report_id: str | None = None  # grouping: "is this the same report as that one?"
    other_page: PageRef | None = None


class GroupingResult(BaseModel):
    item_id: int
    merged: bool


class VerifyResult(BaseModel):
    value_id: str
    status: str
    corrected: bool


class RejectResult(BaseModel):
    value_id: str
    status: str


class DismissResult(BaseModel):
    item_id: int
    status: str


class Patient(BaseModel):
    id: int
    display_name: str
    sex: str | None
    birth_year: int | None


class AssignResult(BaseModel):
    report_id: str
    patient_id: int


class TimelinePoint(BaseModel):
    value_id: str
    lab_test_key: str | None
    label: str
    value: str
    unit: str | None
    collection_date: str | None
    status: str
    human_verified: bool


class BriefValue(BaseModel):
    value_id: str
    value: str
    unit: str | None
    collection_date: str | None
    document_id: str
    page_no: int
    reviewed_by: str | None
    range: str | None = None
    flag: str | None = None


class BriefLabTest(BaseModel):
    lab_test_key: str | None
    label: str
    values: list[BriefValue]
    unchecked_newer: bool = False  # a newer value of this test is waiting for a person


class BriefPatient(BaseModel):
    id: int
    display_name: str


class Brief(BaseModel):
    patient: BriefPatient
    lab_tests: list[BriefLabTest]
    note: str


class TraceAttempt(BaseModel):
    attempt: int
    started_at: str | None
    ended_at: str | None
    outcome: str | None
    error: str | None
    worker: str


class ReopenResult(BaseModel):
    value_id: str
    status: str


class NotOursResult(BaseModel):
    report_id: str
    rejected: int


class TraceStep(BaseModel):
    step: str
    status: str
    attempts: int
    deferrals: int
    last_error: str | None
    output: str | None
    run_after: str | None = None
    attempts_detail: list[TraceAttempt]


class TraceCall(BaseModel):
    page_no: int
    model: str
    cache_hit: bool
    latency_s: float | None
    input_tokens: int | None
    output_tokens: int | None
    outcome: str
    error: str | None
    ts: str | None


class TraceValue(BaseModel):
    id: str
    label: str
    value: str
    unit: str | None
    status: str
    gates: dict[str, Any]


class TraceDocument(BaseModel):
    id: str
    status: str
    source: str
    received_at: str | None


class Trace(BaseModel):
    document: TraceDocument
    steps: list[TraceStep]
    llm_calls: list[TraceCall]
    report_values: list[TraceValue]
