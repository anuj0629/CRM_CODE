"""Builds the *minimal* customer context sent to an AI provider.

Data minimisation: no e-mail, phone, street address or surname is ever included. Only what is needed to
reason about the relationship is sent: first name, lifecycle stage, order history and recent interactions.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.domain.money import from_cents
from app.models import Communication, Customer, FollowUp, Order, Tag
from app.models.enums import FollowUpStatus


def _days_since(value: datetime | None, now: datetime) -> int | None:
    return None if value is None else max(0, (now - value).days)


def order_history(db: Session, customer_id: int, limit: int) -> list[dict]:
    orders = db.scalars(select(Order).where(Order.customer_id == customer_id)
                        .order_by(Order.date_created_gmt.desc()).limit(limit))
    return [
        {"number": o.number, "date": o.date_created_gmt.date().isoformat(), "status": o.status,
         "total": f"{from_cents(o.total_cents)} {o.currency}",
         "items": [f"{i.name} x{i.quantity}" for i in o.items][:6]}
        for o in orders
    ]


def communication_history(db: Session, customer_id: int, limit: int) -> list[dict]:
    comms = db.scalars(select(Communication).where(Communication.customer_id == customer_id)
                       .order_by(Communication.occurred_at.desc()).limit(limit))
    return [
        {"date": c.occurred_at.date().isoformat(), "channel": c.channel, "direction": c.direction,
         "status": c.status, "subject": c.subject or "", "excerpt": c.body[:200]}
        for c in comms
    ]


def build_customer_context(db: Session, customer: Customer, now: datetime | None = None,
                           order_limit: int = 10, comm_limit: int = 10) -> dict:
    now = now or utcnow()
    orders = order_history(db, customer.id, order_limit)
    problem_orders = sum(1 for o in orders if o["status"] in ("refunded", "cancelled", "failed"))
    follow_ups = db.scalars(select(FollowUp).where(FollowUp.customer_id == customer.id,
                                                   FollowUp.status == FollowUpStatus.OPEN.value)
                            .order_by(FollowUp.due_at))
    aov = customer.total_spent_cents // customer.order_count if customer.order_count else 0
    currency = db.scalar(select(Order.currency).where(Order.customer_id == customer.id).limit(1)) or "USD"
    return {
        "today": now.date().isoformat(),
        "customer": {
            "customer_id": customer.id,
            "first_name": customer.first_name or "Customer",
            "lifecycle_stage": customer.lifecycle_stage,
            "source": customer.source,
            "country": customer.country,
            "customer_since": (customer.woo_date_created or customer.created_at).date().isoformat(),
            "paid_order_count": customer.order_count,
            "total_spent": f"{from_cents(customer.total_spent_cents)} {currency}",
            "total_spent_cents": customer.total_spent_cents,
            "average_order_value": f"{from_cents(aov)} {currency}",
            "days_since_last_order": _days_since(customer.last_order_at, now),
            "existing_tags": [t.name for t in customer.tags],
            "refunded_cancelled_or_failed_recent_orders": problem_orders,
        },
        "orders": orders,
        "communications": communication_history(db, customer.id, comm_limit),
        "open_follow_ups": [{"title": f.title, "due": f.due_at.date().isoformat(),
                             "overdue": f.due_at < now} for f in follow_ups],
        "allowed_tags": list(db.scalars(select(Tag.name).order_by(Tag.name))),
    }
