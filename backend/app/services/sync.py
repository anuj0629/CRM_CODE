"""WooCommerce -> CRM synchronisation (verified API notes: CRM_DOCUMENT/docs/research/WOOCOMMERCE_API_NOTES.md).

- Customers: full paged scan (the v3 customers endpoint has no modified-date filter).
- Orders: full import, or incremental with modified_after = cursor - 5 min overlap.
- Idempotent upserts keyed on WooCommerce IDs, and a content hash to skip unchanged records. Re-running
  any sync is always safe.
- Each record is processed in its own SAVEPOINT. A bad record is logged to sync_errors and the job
  continues (status "partial"). An API failure marks the job "failed".
- The order cursor only advances after an incremental run with zero failures.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import utcnow
from app.core.errors import ConflictError
from app.core.logging import log_event
from app.domain.dates import parse_woo_gmt
from app.domain.money import from_cents, to_cents
from app.domain.normalize import normalize_country, normalize_email, normalize_phone
from app.integrations.woocommerce.gateway import WooCommerceError, WooCommerceGateway
from app.integrations.woocommerce.schemas import WooCustomer, WooOrder
from app.models import Customer, IntegrationState, Order, OrderItem, SyncError, SyncJob
from app.models.enums import CustomerSource, SyncStatus
from app.services.activity import add_activity
from app.services.audit import record_audit
from app.services.context import SYNC_ACTOR, Actor
from app.services.metrics import recompute_all_lifecycles, recompute_customer_metrics

logger = logging.getLogger("app.sync")
CURSOR_OVERLAP = timedelta(minutes=5)
STALE_JOB_AFTER = timedelta(minutes=30)


def _content_hash(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def _empty_stats() -> dict[str, int]:
    return {"fetched": 0, "created": 0, "updated": 0, "unchanged": 0, "failed": 0}


class SyncService:
    def __init__(self, db: Session, gateway: WooCommerceGateway, settings: Settings,
                 clock: Callable[[], datetime] = utcnow):
        self.db = db
        self.gateway = gateway
        self.settings = settings
        self.clock = clock

    @property
    def cursor_key(self) -> str:
        return f"orders_modified_after:{self.gateway.mode}"

    # ------------------------------------------------------------------ jobs
    def run(self, kind: str = "full", trigger: str = "manual", actor: Actor = SYNC_ACTOR) -> SyncJob:
        db = self.db
        running = db.scalar(select(SyncJob).where(SyncJob.status == SyncStatus.RUNNING.value)
                            .order_by(SyncJob.started_at.desc()))
        if running is not None:
            if self.clock() - running.started_at < STALE_JOB_AFTER:
                raise ConflictError("A sync is already running.", code="sync_in_progress",
                                    details={"job_id": running.id})
            running.status = SyncStatus.FAILED.value
            running.error_summary = "Marked failed: job did not finish (stale)."
            running.finished_at = self.clock()

        job = SyncJob(kind=kind, trigger=trigger, mode=self.gateway.mode, status=SyncStatus.RUNNING.value,
                      started_at=self.clock(), stats={}, triggered_by_id=actor.user_id)
        db.add(job)
        db.commit()
        job_id = job.id
        log_event(logger, "sync started", job_id=job_id, kind=kind, mode=self.gateway.mode)

        try:
            if kind in ("full", "customers"):
                self._sync_customers(job)
            if kind in ("full", "orders"):
                self._sync_orders(job, incremental=(kind == "orders"))
            # Stages depend on "days since last order", so they age even when no order changes.
            # Refreshing every customer on each sync keeps segments (active -> at risk -> lapsed) current.
            recompute_all_lifecycles(db, self.settings, self.clock())
            db.commit()
            failed = sum(section.get("failed", 0) for section in job.stats.values())
            job.status = (SyncStatus.PARTIAL if failed else SyncStatus.SUCCEEDED).value
        except WooCommerceError as exc:
            db.rollback()
            job = db.get(SyncJob, job_id)  # type: ignore[assignment]
            job.status = SyncStatus.FAILED.value
            job.error_summary = f"{exc.code}: {exc.message}"
            log_event(logger, "sync failed", logging.WARNING, job_id=job_id, code=exc.code)
        job.finished_at = self.clock()
        record_audit(db, actor, "sync.completed", "sync_job", job.id,
                     after={"kind": kind, "status": job.status, "stats": job.stats})
        db.commit()
        log_event(logger, "sync finished", job_id=job_id, status=job.status, stats=job.stats)
        return job

    def _record_error(self, job: SyncJob, resource: str, woo_id: int | None, exc: Exception) -> None:
        message = exc.message if isinstance(exc, WooCommerceError) else f"{type(exc).__name__}: {exc}"
        self.db.add(SyncError(sync_job_id=job.id, resource=resource, woo_id=woo_id, message=message[:1000]))

    def _sync_customers(self, job: SyncJob) -> None:
        stats = _empty_stats()
        page = 1
        while True:
            result = self.gateway.list_customers(page=page, per_page=self.settings.woo_per_page)
            for wc in result.items:
                stats["fetched"] += 1
                try:
                    with self.db.begin_nested():
                        stats[self.upsert_customer(wc)] += 1
                except Exception as exc:  # isolate the bad record, keep going
                    stats["failed"] += 1
                    self._record_error(job, "customer", wc.id, exc)
            job.stats = {**job.stats, "customers": dict(stats)}
            self.db.commit()
            if page >= result.total_pages or not result.items:
                break
            page += 1

    def _sync_orders(self, job: SyncJob, incremental: bool) -> None:
        stats = _empty_stats()
        modified_after = None
        if incremental:
            state = self.db.get(IntegrationState, self.cursor_key)
            cursor = parse_woo_gmt(state.value) if state else None
            modified_after = cursor - CURSOR_OVERLAP if cursor else None
        affected: set[int] = set()
        page = 1
        while True:
            result = self.gateway.list_orders(page=page, per_page=self.settings.woo_per_page,
                                              modified_after=modified_after)
            for wo in result.items:
                stats["fetched"] += 1
                try:
                    with self.db.begin_nested():
                        outcome, customer_id = self.upsert_order(wo)
                    stats[outcome] += 1
                    if customer_id and outcome != "unchanged":
                        affected.add(customer_id)
                except Exception as exc:
                    stats["failed"] += 1
                    self._record_error(job, "order", wo.id, exc)
            job.stats = {**job.stats, "orders": dict(stats)}
            self.db.commit()
            if page >= result.total_pages or not result.items:
                break
            page += 1

        recompute_customer_metrics(self.db, affected, self.settings, self.clock())
        if stats["failed"] == 0:
            state = self.db.get(IntegrationState, self.cursor_key)
            value = job.started_at.isoformat()
            if state is None:
                self.db.add(IntegrationState(key=self.cursor_key, value=value))
            else:
                state.value = value
        self.db.commit()

    # ------------------------------------------------------------------ upserts
    def upsert_customer(self, wc: WooCustomer) -> str:
        db = self.db
        fingerprint = _content_hash(wc.model_dump(exclude={"date_modified_gmt"}))
        customer = db.scalar(select(Customer).where(Customer.woo_customer_id == wc.id))
        email = wc.email or wc.billing.email or None
        email_norm = normalize_email(email)
        if customer is None and email_norm:
            # A guest or manual record with the same e-mail becomes linked to the WooCommerce account.
            customer = db.scalar(select(Customer).where(Customer.email_normalized == email_norm,
                                                        Customer.woo_customer_id.is_(None),
                                                        Customer.merged_into_id.is_(None)))
        if customer is not None and customer.woo_customer_id == wc.id and customer.woo_hash == fingerprint:
            customer.last_synced_at = self.clock()
            return "unchanged"

        created = customer is None
        linking = customer is not None and customer.woo_customer_id is None
        if customer is None:
            customer = Customer()
            db.add(customer)
        customer.woo_customer_id = wc.id
        customer.source = CustomerSource.WOOCOMMERCE.value
        customer.email = email
        customer.email_normalized = email_norm
        customer.first_name = wc.first_name or wc.billing.first_name or ""
        customer.last_name = wc.last_name or wc.billing.last_name or ""
        customer.phone = wc.billing.phone or None
        customer.phone_normalized = normalize_phone(wc.billing.phone)
        customer.company = wc.billing.company or None
        customer.city = wc.billing.city or None
        customer.country = normalize_country(wc.billing.country)
        customer.woo_date_created = parse_woo_gmt(wc.date_created_gmt)
        customer.woo_hash = fingerprint
        customer.deleted_in_woo = False
        customer.last_synced_at = self.clock()
        db.flush()
        if created:
            add_activity(db, customer.id, "synced_from_woocommerce",
                         f"Imported from WooCommerce (customer #{wc.id})", SYNC_ACTOR,
                         occurred_at=customer.woo_date_created)
        elif linking:
            add_activity(db, customer.id, "synced_from_woocommerce",
                         f"Linked to WooCommerce account #{wc.id}", SYNC_ACTOR)
        else:
            add_activity(db, customer.id, "synced_from_woocommerce", "Profile updated from WooCommerce", SYNC_ACTOR)
        return "created" if created else "updated"

    def _resolve_customer(self, wo: WooOrder) -> int | None:
        db = self.db
        if wo.customer_id > 0:
            found = db.scalar(select(Customer.id).where(Customer.woo_customer_id == wo.customer_id))
            if found:
                return found
            try:  # fetch-on-demand: the order references a customer we have not imported yet
                self.upsert_customer(self.gateway.get_customer(wo.customer_id))
                found = db.scalar(select(Customer.id).where(Customer.woo_customer_id == wo.customer_id))
                if found:
                    return found
            except WooCommerceError:
                pass  # fall back to e-mail matching below
        email_norm = normalize_email(wo.billing.email)
        if not email_norm:
            return None
        found = db.scalar(select(Customer.id).where(Customer.email_normalized == email_norm))
        if found:
            return found
        guest = Customer(
            source=CustomerSource.GUEST_ORDER.value,
            email=wo.billing.email,
            email_normalized=email_norm,
            first_name=wo.billing.first_name or "",
            last_name=wo.billing.last_name or "",
            phone=wo.billing.phone or None,
            phone_normalized=normalize_phone(wo.billing.phone),
            company=wo.billing.company or None,
            city=wo.billing.city or None,
            country=normalize_country(wo.billing.country),
            last_synced_at=self.clock(),
        )
        db.add(guest)
        db.flush()
        add_activity(db, guest.id, "synced_from_woocommerce",
                     f"Created from guest checkout (order #{wo.number or wo.id})", SYNC_ACTOR,
                     occurred_at=parse_woo_gmt(wo.date_created_gmt))
        return guest.id

    def upsert_order(self, wo: WooOrder) -> tuple[str, int | None]:
        db = self.db
        fingerprint = _content_hash(wo.model_dump())
        order = db.scalar(select(Order).where(Order.woo_order_id == wo.id))
        if order is not None and order.woo_hash == fingerprint:
            order.last_synced_at = self.clock()
            return "unchanged", order.customer_id

        customer_id = self._resolve_customer(wo)
        created = order is None
        old_status = None if order is None else order.status
        if order is None:
            order = Order(woo_order_id=wo.id)
            db.add(order)
        date_created = parse_woo_gmt(wo.date_created_gmt) or self.clock()
        order.number = wo.number or str(wo.id)
        order.customer_id = customer_id
        order.woo_customer_id = wo.customer_id
        order.status = wo.status
        order.currency = (wo.currency or "USD")[:3].upper()
        order.total_cents = to_cents(wo.total)
        order.total_tax_cents = to_cents(wo.total_tax)
        order.discount_cents = to_cents(wo.discount_total)
        order.shipping_cents = to_cents(wo.shipping_total)
        order.payment_method_title = wo.payment_method_title or None
        order.billing_email = wo.billing.email or None
        order.billing_first_name = wo.billing.first_name or None
        order.billing_last_name = wo.billing.last_name or None
        order.billing_city = wo.billing.city or None
        order.billing_country = normalize_country(wo.billing.country)
        order.customer_note = wo.customer_note or None
        order.date_created_gmt = date_created
        order.date_modified_gmt = parse_woo_gmt(wo.date_modified_gmt)
        order.date_paid_gmt = parse_woo_gmt(wo.date_paid_gmt)
        order.date_completed_gmt = parse_woo_gmt(wo.date_completed_gmt)
        order.woo_hash = fingerprint
        order.last_synced_at = self.clock()
        order.items = [
            OrderItem(woo_line_item_id=li.id, product_id=li.product_id or None, variation_id=li.variation_id or None,
                      name=li.name or "Item", sku=li.sku or None, quantity=li.quantity, total_cents=to_cents(li.total))
            for li in wo.line_items
        ]
        db.flush()

        if customer_id:
            amount = f"{order.currency} {from_cents(order.total_cents)}"
            if created:
                add_activity(db, customer_id, "order_placed",
                             f"Order #{order.number} placed: {amount} ({order.status})",
                             SYNC_ACTOR, details={"order_id": order.id}, occurred_at=date_created)
            elif old_status != order.status:
                add_activity(db, customer_id, "order_status_changed",
                             f"Order #{order.number}: {old_status} → {order.status}", SYNC_ACTOR,
                             details={"order_id": order.id}, occurred_at=order.date_modified_gmt or self.clock())
        return ("created" if created else "updated"), customer_id
