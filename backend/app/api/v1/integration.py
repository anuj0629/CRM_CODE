from __future__ import annotations

import json

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.database import get_db
from app.core.deps import get_current_user, get_gateway, get_settings_dep, require_admin
from app.core.errors import AppError, NotFoundError
from app.domain.webhook_signature import compute_signature
from app.integrations.woocommerce.demo_gateway import DemoWooGateway
from app.integrations.woocommerce.gateway import WooCommerceGateway
from app.models import Customer, IntegrationState, Order, SyncError, SyncJob, User, WebhookEvent
from app.schemas.common import Page
from app.schemas.integration import (
    ConnectionTestOut,
    IntegrationStatus,
    SyncErrorOut,
    SyncJobDetail,
    SyncJobOut,
    SyncRequest,
    WebhookEventOut,
)
from app.services.context import Actor
from app.services.sync import SyncService
from app.services.webhooks import process_webhook_event, receive_webhook

router = APIRouter(tags=["integration"])


@router.get("/integration/status", response_model=IntegrationStatus, dependencies=[Depends(get_current_user)])
def integration_status(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_settings_dep),
                       gateway: WooCommerceGateway = Depends(get_gateway)) -> IntegrationStatus:
    jobs = db.scalars(select(SyncJob).order_by(SyncJob.started_at.desc()).limit(8)).all()
    errors = db.scalars(select(SyncError).order_by(SyncError.created_at.desc()).limit(10)).all()
    hooks = db.scalars(select(WebhookEvent).order_by(WebhookEvent.received_at.desc()).limit(10)).all()
    cursor = db.get(IntegrationState, f"orders_modified_after:{gateway.mode}")
    return IntegrationStatus(
        mode=gateway.mode,
        store_url=(settings.woo_store_url or None) if gateway.mode == "live" else None,
        credentials_configured=bool(settings.woo_consumer_key.get_secret_value()
                                    and settings.woo_consumer_secret.get_secret_value()),
        webhook_secret_configured=bool(settings.effective_webhook_secret),
        webhook_url_path="/api/v1/webhooks/woocommerce",
        gateway_error=getattr(request.app.state, "gateway_error", None),
        last_jobs=[SyncJobOut.model_validate(j) for j in jobs],
        recent_errors=[SyncErrorOut.model_validate(e) for e in errors],
        recent_webhooks=[WebhookEventOut.model_validate(h) for h in hooks],
        orders_cursor=cursor.value if cursor else None,
        synced_customers=db.scalar(select(func.count(Customer.id)).where(Customer.woo_customer_id.is_not(None))) or 0,
        synced_orders=db.scalar(select(func.count(Order.id))) or 0,
    )


@router.post("/integration/test-connection", response_model=ConnectionTestOut,
             dependencies=[Depends(get_current_user)])
def test_connection(gateway: WooCommerceGateway = Depends(get_gateway)) -> ConnectionTestOut:
    info = gateway.check_connection()
    return ConnectionTestOut(ok=info.ok, mode=info.mode, message=info.message, details=info.details)


@router.post("/sync", response_model=SyncJobOut)
def run_sync(body: SyncRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin),
             gateway: WooCommerceGateway = Depends(get_gateway),
             settings: Settings = Depends(get_settings_dep)) -> SyncJob:
    return SyncService(db, gateway, settings).run(body.kind, "manual", Actor.for_user(admin))


@router.get("/sync/jobs", response_model=Page[SyncJobOut], dependencies=[Depends(get_current_user)])
def list_jobs(db: Session = Depends(get_db), page: int = Query(1, ge=1),
              page_size: int = Query(20, ge=1, le=100)) -> Page[SyncJobOut]:
    total = db.scalar(select(func.count(SyncJob.id))) or 0
    rows = db.scalars(select(SyncJob).order_by(SyncJob.started_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=[SyncJobOut.model_validate(j) for j in rows], page=page, page_size=page_size, total=total)


@router.get("/sync/jobs/{job_id}", response_model=SyncJobDetail, dependencies=[Depends(get_current_user)])
def get_job(job_id: int, db: Session = Depends(get_db)) -> SyncJobDetail:
    job = db.get(SyncJob, job_id)
    if job is None:
        raise NotFoundError("Sync job not found.")
    detail = SyncJobDetail.model_validate(job)
    detail.errors = [SyncErrorOut.model_validate(e) for e in
                     db.scalars(select(SyncError).where(SyncError.sync_job_id == job_id).order_by(SyncError.id))]
    return detail


def _receive(state, body: bytes, headers) -> dict:
    with state.session_factory() as db:
        return receive_webhook(db, state.settings, body, headers)


def _process(state, event_id: int) -> None:
    with state.session_factory() as db:
        process_webhook_event(db, state.woo_gateway, state.settings, event_id)


@router.post("/webhooks/woocommerce")
async def woocommerce_webhook(request: Request, background: BackgroundTasks) -> dict:
    """Signature-authenticated (no session cookie). The raw body is needed for HMAC verification.
    Replies immediately; the resource is re-fetched and upserted in a background task."""
    body = await request.body()
    result = await run_in_threadpool(_receive, request.app.state, body, request.headers)
    if result.get("status") == "accepted":
        background.add_task(_process, request.app.state, result["event_id"])
    return result


@router.post("/integration/demo/simulate-order", dependencies=[Depends(require_admin)])
def simulate_order(request: Request, deliver_webhook: bool = True, db: Session = Depends(get_db),
                   gateway: WooCommerceGateway = Depends(get_gateway),
                   settings: Settings = Depends(get_settings_dep)) -> dict:
    """Demo mode only: a new order "appears" in the demo store, optionally followed by a signed webhook."""
    if not isinstance(gateway, DemoWooGateway):
        raise AppError("Store simulation is only available in demo mode.", code="demo_only")
    order = gateway.simulate_new_order()
    result: dict = {"woo_order_id": order.id, "webhook": None}
    if deliver_webhook:
        body = json.dumps(order.model_dump()).encode()
        headers = {"x-wc-webhook-topic": "order.created", "x-wc-webhook-resource": "order",
                   "x-wc-webhook-event": "created",
                   "x-wc-webhook-signature": compute_signature(settings.effective_webhook_secret, body)}
        received = receive_webhook(db, settings, body, headers)
        if received.get("status") == "accepted":
            process_webhook_event(db, gateway, settings, received["event_id"])
        result["webhook"] = received
    return result
