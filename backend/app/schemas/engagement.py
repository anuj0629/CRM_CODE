from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel

LoggableChannel = Literal["email", "phone", "sms", "meeting", "internal_note"]
RecordStatus = Literal["logged", "draft"]


class FollowUpInline(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    due_at: datetime


class CommunicationCreate(BaseModel):
    customer_id: int
    order_id: int | None = None
    channel: LoggableChannel
    direction: Literal["inbound", "outbound", "internal"]
    subject: str | None = Field(default=None, max_length=200)
    body: str = Field(min_length=1, max_length=5000)
    status: RecordStatus = "logged"
    occurred_at: datetime | None = None
    follow_up: FollowUpInline | None = None

    @field_validator("body")
    @classmethod
    def _body(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Body cannot be blank")
        return v.strip()


class CommunicationUpdate(BaseModel):
    subject: str | None = Field(default=None, max_length=200)
    body: str | None = Field(default=None, min_length=1, max_length=5000)
    status: RecordStatus | None = None
    occurred_at: datetime | None = None


class PostToWooRequest(BaseModel):
    confirm: bool = Field(description="Must be true: the user confirmed the write to WooCommerce.")
    customer_note: bool = Field(
        default=False, description="If true, WooCommerce shows the note to the customer and notifies them."
    )


class CommunicationOut(ORMModel):
    id: int
    customer_id: int
    customer_name: str | None = None
    order_id: int | None
    order_number: str | None = None
    channel: str
    direction: str
    subject: str | None
    body: str
    status: str
    occurred_at: datetime
    created_by_id: int | None
    created_by_name: str | None = None
    woo_note_id: int | None
    posted_at: datetime | None
    error: str | None
    created_at: datetime


class FollowUpCreate(BaseModel):
    customer_id: int
    title: str = Field(min_length=3, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    due_at: datetime
    assigned_to_id: int | None = None


class FollowUpUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    due_at: datetime | None = None
    status: Literal["open", "done", "cancelled"] | None = None


class FollowUpOut(ORMModel):
    id: int
    customer_id: int
    customer_name: str | None = None
    communication_id: int | None
    title: str
    notes: str | None
    due_at: datetime
    status: str
    source: str
    assigned_to_id: int | None
    assigned_to_name: str | None = None
    completed_at: datetime | None
    created_at: datetime
    is_overdue: bool = False
