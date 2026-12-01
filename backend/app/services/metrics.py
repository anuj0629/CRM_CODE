"""Keeps the denormalised customer order metrics and lifecycle stage in sync with orders."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import utcnow
from app.domain.lifecycle import LifecycleThresholds, compute_lifecycle
from app.models import Customer, Order
from app.models.enums import COUNTED_ORDER_STATUSES


def thresholds_from(settings: Settings) -> LifecycleThresholds:
    return LifecycleThresholds(
        new_days=settings.lifecycle_new_days,
        active_days=settings.lifecycle_active_days,
        at_risk_days=settings.lifecycle_at_risk_days,
        loyal_min_orders=settings.lifecycle_loyal_min_orders,
    )


def recompute_customer_metrics(
    db: Session, customer_ids: Iterable[int | None], settings: Settings, now: datetime | None = None
) -> None:
    now = now or utcnow()
    thresholds = thresholds_from(settings)
    counted = [s.value for s in COUNTED_ORDER_STATUSES]
    for cid in {c for c in customer_ids if c is not None}:
        customer = db.get(Customer, cid)
        if customer is None:
            continue
        count, spent, first, last = db.execute(
            select(
                func.count(Order.id),
                func.coalesce(func.sum(Order.total_cents), 0),
                func.min(Order.date_created_gmt),
                func.max(Order.date_created_gmt),
            ).where(Order.customer_id == cid, Order.status.in_(counted))
        ).one()
        customer.order_count = int(count or 0)
        customer.total_spent_cents = int(spent or 0)
        customer.first_order_at = first
        customer.last_order_at = last
        customer.lifecycle_stage = compute_lifecycle(customer.order_count, first, last, now, thresholds).value


def recompute_all_lifecycles(db: Session, settings: Settings, now: datetime | None = None) -> None:
    ids = db.scalars(select(Customer.id).where(Customer.merged_into_id.is_(None))).all()
    recompute_customer_metrics(db, ids, settings, now)
