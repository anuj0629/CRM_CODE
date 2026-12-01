"""Dashboard metrics, all computed from real database rows (no hard-coded numbers)."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import Activity, Customer, FollowUp, Order, SyncJob, WebhookEvent
from app.models.enums import COUNTED_ORDER_STATUSES, FollowUpStatus


def dashboard_summary(db: Session, mode: str, now: datetime | None = None) -> dict:
    now = now or utcnow()
    since_30 = now - timedelta(days=30)
    counted = [s.value for s in COUNTED_ORDER_STATUSES]
    active = Customer.merged_into_id.is_(None)

    customers_total = db.scalar(select(func.count(Customer.id)).where(active)) or 0
    joined = func.coalesce(Customer.woo_date_created, Customer.created_at)
    new_customers = db.scalar(select(func.count(Customer.id)).where(active, joined >= since_30)) or 0
    orders_total = db.scalar(select(func.count(Order.id))) or 0
    orders_30 = db.scalar(select(func.count(Order.id)).where(Order.date_created_gmt >= since_30)) or 0
    revenue_30, paid_30 = db.execute(
        select(func.coalesce(func.sum(Order.total_cents), 0), func.count(Order.id))
        .where(Order.date_created_gmt >= since_30, Order.status.in_(counted))
    ).one()
    revenue_all = db.scalar(
        select(func.coalesce(func.sum(Order.total_cents), 0)).where(Order.status.in_(counted))) or 0
    currency = db.scalar(
        select(Order.currency).group_by(Order.currency).order_by(func.count().desc()).limit(1)) or "USD"

    by_status = dict(db.execute(select(Order.status, func.count(Order.id)).group_by(Order.status)).all())
    by_stage = dict(db.execute(select(Customer.lifecycle_stage, func.count(Customer.id)).where(active)
                               .group_by(Customer.lifecycle_stage)).all())

    day = func.date(Order.date_created_gmt)
    daily = {
        str(k)[:10]: v  # SQLite returns 'YYYY-MM-DD' strings, PostgreSQL returns date objects
        for k, v in db.execute(
            select(day, func.coalesce(func.sum(Order.total_cents), 0))
            .where(Order.date_created_gmt >= since_30, Order.status.in_(counted)).group_by(day)
        ).all()
    }
    revenue_by_day = []
    for i in range(29, -1, -1):
        d = (now - timedelta(days=i)).date().isoformat()
        revenue_by_day.append({"date": d, "revenue_cents": int(daily.get(d, 0))})

    name = (Customer.first_name + " " + Customer.last_name)
    recent_orders = [
        {"id": o.id, "number": o.number, "status": o.status, "total_cents": o.total_cents, "currency": o.currency,
         "date_created_gmt": o.date_created_gmt, "customer_id": o.customer_id,
         "customer_name": (n or "").strip() or None}
        for o, n in db.execute(select(Order, name).outerjoin(Customer, Customer.id == Order.customer_id)
                               .order_by(Order.date_created_gmt.desc()).limit(6)).all()
    ]
    recent_activity = [
        {"id": a.id, "type": a.type, "summary": a.summary, "occurred_at": a.occurred_at, "customer_id": a.customer_id,
         "customer_name": (n or "").strip(), "actor_type": a.actor_type}
        for a, n in db.execute(select(Activity, name).join(Customer, Customer.id == Activity.customer_id)
                               .where(Activity.occurred_at <= now)
                               .order_by(Activity.occurred_at.desc(), Activity.id.desc()).limit(8)).all()
    ]
    open_fu = FollowUp.status == FollowUpStatus.OPEN.value
    overdue = db.scalar(select(func.count(FollowUp.id)).where(open_fu, FollowUp.due_at < now)) or 0
    due_week = db.scalar(select(func.count(FollowUp.id)).where(
        open_fu, FollowUp.due_at >= now, FollowUp.due_at < now + timedelta(days=7))) or 0

    last_job = db.scalar(select(SyncJob).order_by(SyncJob.started_at.desc()).limit(1))
    last_success = db.scalar(select(SyncJob.finished_at).where(SyncJob.status.in_(["succeeded", "partial"]))
                             .order_by(SyncJob.finished_at.desc()).limit(1))
    last_webhook = db.scalar(select(func.max(WebhookEvent.received_at)))

    return {
        "data_mode": mode,
        "currency": currency,
        "customers_total": customers_total,
        "new_customers_30d": new_customers,
        "orders_total": orders_total,
        "orders_30d": orders_30,
        "revenue_30d_cents": int(revenue_30),
        "revenue_all_time_cents": int(revenue_all),
        "avg_order_value_30d_cents": int(revenue_30 / paid_30) if paid_30 else 0,
        "orders_by_status": by_status,
        "customers_by_stage": by_stage,
        "revenue_by_day": revenue_by_day,
        "recent_orders": recent_orders,
        "recent_activity": recent_activity,
        "follow_ups": {"overdue": overdue, "due_next_7_days": due_week},
        "sync": {
            "last_job": None if last_job is None else {
                "id": last_job.id, "kind": last_job.kind, "status": last_job.status, "mode": last_job.mode,
                "started_at": last_job.started_at, "finished_at": last_job.finished_at,
                "error_summary": last_job.error_summary,
            },
            "last_success_at": last_success,
            "last_webhook_at": last_webhook,
        },
    }
