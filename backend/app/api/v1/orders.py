from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.schemas.common import Page
from app.schemas.orders import OrderDetail, OrderSummary
from app.services import orders as service

router = APIRouter(prefix="/orders", tags=["orders"], dependencies=[Depends(get_current_user)])


@router.get("", response_model=Page[OrderSummary])
def list_orders(
    db: Session = Depends(get_db),
    q: str | None = Query(None, max_length=100),
    status: str | None = None,
    customer_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    min_total_cents: int | None = Query(None, ge=0),
    sort: Literal["date", "total", "number"] = "date",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> Page[OrderSummary]:
    rows, total = service.list_orders(db, q=q, status=status, customer_id=customer_id, date_from=date_from,
                                      date_to=date_to, min_total_cents=min_total_cents, sort=sort, order=order,
                                      page=page, page_size=page_size)
    items = []
    for o, name, count in rows:
        item = OrderSummary.model_validate(o)
        item.customer_name, item.item_count = name, count
        items.append(item)
    return Page(items=items, page=page, page_size=page_size, total=total)


@router.get("/{order_id}", response_model=OrderDetail)
def get_order(order_id: int, db: Session = Depends(get_db)) -> OrderDetail:
    order, name = service.get_order(db, order_id)
    detail = OrderDetail.model_validate(order)
    detail.customer_name = name
    detail.item_count = sum(i.quantity for i in order.items)
    return detail
