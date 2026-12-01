"""WooCommerce webhook receiver: verify -> store in inbox (deduplicated) -> acknowledge -> fetch-on-notify.

Webhooks are only *hints*. Processing re-reads the resource through the gateway instead of trusting the
payload, and manual or incremental sync remains the source of truth.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import utcnow
from app.core.errors import AppError, UnauthorizedError
from app.core.logging import log_event
from app.domain.webhook_signature import verify_signature
from app.integrations.woocommerce.gateway import WooCommerceGateway
from app.models import Customer, Order, WebhookEvent
from app.services.activity import add_activity
from app.services.context import SYNC_ACTOR
from app.services.metrics import recompute_customer_metrics
from app.services.sync import SyncService

logger = logging.getLogger("app.webhooks")
SUPPORTED_RESOURCES = {"customer", "order"}


def receive_webhook(db: Session, settings: Settings, body: bytes, headers: Mapping[str, str]) -> dict:
    topic = headers.get("x-wc-webhook-topic")
    if not topic:
        # WooCommerce sends a ping (form body "webhook_id=<n>") when a webhook is created; acknowledge it.
        if body.strip().startswith(b"webhook_id="):
            return {"status": "ping"}
        raise UnauthorizedError("Missing webhook headers.", code="invalid_webhook")

    if not verify_signature(settings.effective_webhook_secret, body, headers.get("x-wc-webhook-signature")):
        log_event(logger, "webhook rejected: invalid signature", logging.WARNING, topic=topic)
        raise UnauthorizedError("Invalid webhook signature.", code="invalid_signature")

    try:
        payload = json.loads(body)
        resource_id = int(payload["id"])
    except (ValueError, KeyError, TypeError) as exc:
        raise AppError("Webhook payload is not a valid WooCommerce resource.", code="invalid_payload") from exc

    resource = headers.get("x-wc-webhook-resource") or topic.split(".", 1)[0]
    if resource not in SUPPORTED_RESOURCES:
        return {"status": "ignored", "reason": f"resource '{resource}' is not synced by the CRM"}

    event = WebhookEvent(
        topic=topic,
        resource=resource,
        resource_id=resource_id,
        woo_modified_gmt=str(payload.get("date_modified_gmt") or ""),
        delivery_id=headers.get("x-wc-webhook-delivery-id"),
        status="received",
    )
    db.add(event)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return {"status": "duplicate"}
    log_event(logger, "webhook accepted", topic=topic, resource_id=resource_id, event_id=event.id)
    return {"status": "accepted", "event_id": event.id}


def process_webhook_event(db: Session, gateway: WooCommerceGateway, settings: Settings, event_id: int) -> None:
    event = db.get(WebhookEvent, event_id)
    if event is None or event.status != "received":
        return
    try:
        sync = SyncService(db, gateway, settings)
        if event.topic.endswith(".deleted"):
            _mark_deleted(db, event)
        elif event.resource == "customer":
            sync.upsert_customer(gateway.get_customer(event.resource_id))
        else:
            outcome, customer_id = sync.upsert_order(gateway.get_order(event.resource_id))
            if customer_id and outcome != "unchanged":
                recompute_customer_metrics(db, [customer_id], settings)
        event.status = "processed"
        event.error = None
    except Exception as exc:  # recorded on the event, visible on the Integration page
        db.rollback()
        event = db.get(WebhookEvent, event_id)  # type: ignore[assignment]
        event.status = "failed"
        event.error = f"{type(exc).__name__}: {exc}"[:500]
        log_event(logger, "webhook processing failed", logging.WARNING, event_id=event_id)
    event.processed_at = utcnow()
    db.commit()


def _mark_deleted(db: Session, event: WebhookEvent) -> None:
    if event.resource == "customer":
        customer = db.scalar(select(Customer).where(Customer.woo_customer_id == event.resource_id))
        if customer is not None:
            customer.deleted_in_woo = True
            add_activity(db, customer.id, "synced_from_woocommerce",
                         "Customer account was deleted in WooCommerce (CRM history kept)", SYNC_ACTOR)
    else:
        order = db.scalar(select(Order).where(Order.woo_order_id == event.resource_id))
        if order is not None:
            order.status = "trash"
            if order.customer_id:
                add_activity(db, order.customer_id, "order_status_changed",
                             f"Order #{order.number} was deleted in WooCommerce", SYNC_ACTOR)
