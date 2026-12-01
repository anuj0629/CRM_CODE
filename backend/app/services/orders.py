"""Order queries. Orders are read-only in the CRM: WooCommerce is the system of record."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import Customer, Order, OrderItem


def list_orders(
    db: Session,
    *,
    q: str | None = None,
    status: str | None = None,
    customer_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    min_total_cents: int | None = None,
    sort: Literal["date", "total", "number"] = "date",
    order: Literal["asc", "desc"] = "desc",
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[tuple[Order, str | None, int]], int]:
    item_count = (
        select(func.coalesce(func.sum(OrderItem.quantity), 0))
        .where(OrderItem.order_id == Order.id)
        .correlate(Order)
        .scalar_subquery()
    )
    name = (Customer.first_name + " " + Customer.last_name).label("customer_name")
    stmt = select(Order, name, item_count.label("item_count")).outerjoin(Customer, Customer.id == Order.customer_id)
    if q and q.strip():
        like = f"%{q.strip().lstrip('#')}%"
        stmt = stmt.where(or_(Order.number.ilike(like), Order.billing_email.ilike(like),
                              (Customer.first_name + " " + Customer.last_name).ilike(like),
                              (Order.billing_first_name + " " + Order.billing_last_name).ilike(like)))
    if status:
        stmt = stmt.where(Order.status == status)
    if customer_id:
        stmt = stmt.where(Order.customer_id == customer_id)
    if date_from:
        stmt = stmt.where(Order.date_created_gmt >= date_from)
    if date_to:
        stmt = stmt.where(Order.date_created_gmt <= date_to)
    if min_total_cents is not None:
        stmt = stmt.where(Order.total_cents >= min_total_cents)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    column = {"date": Order.date_created_gmt, "total": Order.total_cents, "number": Order.woo_order_id}[sort]
    stmt = stmt.order_by(column.desc() if order == "desc" else column.asc(), Order.id.desc())
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return [(o, (n or "").strip() or None, int(c or 0)) for o, n, c in rows], total


def get_order(db: Session, order_id: int) -> tuple[Order, str | None]:
    order = db.get(Order, order_id)
    if order is None:
        raise NotFoundError("Order not found.")
    name = None
    if order.customer_id:
        customer = db.get(Customer, order.customer_id)
        name = customer.full_name if customer else None
    return order, name
