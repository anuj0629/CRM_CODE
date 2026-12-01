from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domain.normalize import normalize_country, normalize_email
from app.schemas.common import ORMModel

TAG_COLORS = ("slate", "indigo", "teal", "amber", "rose", "emerald", "sky", "violet")


class TagOut(ORMModel):
    id: int
    name: str
    color: str


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    color: Literal["slate", "indigo", "teal", "amber", "rose", "emerald", "sky", "violet"] = "slate"

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Tag name cannot be blank")
        return v


class CustomerSummary(ORMModel):
    id: int
    full_name: str
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    company: str | None
    city: str | None
    country: str | None
    source: str
    lifecycle_stage: str
    order_count: int
    total_spent_cents: int
    last_order_at: datetime | None
    created_at: datetime
    woo_customer_id: int | None
    tags: list[TagOut] = []


class CustomerDetail(CustomerSummary):
    notes: str | None
    first_order_at: datetime | None
    woo_date_created: datetime | None
    last_synced_at: datetime | None
    deleted_in_woo: bool
    open_follow_ups: int = 0
    woo_owned_fields: list[str] = []


class DuplicateHint(BaseModel):
    customer_id: int
    full_name: str
    email: str | None
    score: int
    reasons: list[str]


class CustomerCreateResult(CustomerDetail):
    possible_duplicates: list[DuplicateHint] = []


class _CustomerFields(BaseModel):
    @field_validator("email", check_fields=False)
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        if normalize_email(v) is None:
            raise ValueError("Enter a valid e-mail address")
        return v.strip()

    @field_validator("country", check_fields=False)
    @classmethod
    def _country(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        code = normalize_country(v)
        if code is None:
            raise ValueError("Use a 2-letter country code, e.g. US, GB, IN")
        return code

    @field_validator("first_name", "last_name", "phone", "company", "city", "notes", check_fields=False)
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if isinstance(v, str) else v


class CustomerCreate(_CustomerFields):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(default="", max_length=100)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=150)
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=2)
    notes: str | None = Field(default=None, max_length=5000)
    tag_ids: list[int] = []

    @model_validator(mode="after")
    def _contact(self):
        if not self.email and not self.phone:
            raise ValueError("Provide at least an e-mail address or a phone number")
        if not self.first_name:
            raise ValueError("First name is required")
        return self


class CustomerUpdate(_CustomerFields):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=150)
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=2)
    notes: str | None = Field(default=None, max_length=5000)


class DuplicatePair(BaseModel):
    score: int
    reasons: list[str]
    a: CustomerSummary
    b: CustomerSummary


class MergeRequest(BaseModel):
    duplicate_id: int


class ActivityOut(ORMModel):
    id: int
    type: str
    summary: str
    details: dict | None
    actor_type: str
    occurred_at: datetime
