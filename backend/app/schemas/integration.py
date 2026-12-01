from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import ORMModel


class SyncRequest(BaseModel):
    kind: Literal["full", "customers", "orders"] = "full"


class SyncErrorOut(ORMModel):
    id: int
    resource: str
    woo_id: int | None
    message: str
    created_at: datetime


class SyncJobOut(ORMModel):
    id: int
    kind: str
    trigger: str
    mode: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    stats: dict
    error_summary: str | None


class SyncJobDetail(SyncJobOut):
    errors: list[SyncErrorOut] = []


class WebhookEventOut(ORMModel):
    id: int
    topic: str
    resource: str
    resource_id: int
    status: str
    received_at: datetime
    processed_at: datetime | None
    error: str | None


class IntegrationStatus(BaseModel):
    mode: str
    store_url: str | None
    credentials_configured: bool
    webhook_secret_configured: bool
    webhook_url_path: str
    gateway_error: str | None
    last_jobs: list[SyncJobOut]
    recent_errors: list[SyncErrorOut]
    recent_webhooks: list[WebhookEventOut]
    orders_cursor: str | None
    synced_customers: int
    synced_orders: int


class ConnectionTestOut(BaseModel):
    ok: bool
    mode: str
    message: str
    details: dict
