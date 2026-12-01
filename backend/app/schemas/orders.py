from __future__ import annotations

from datetime import datetime

from app.schemas.common import ORMModel


class OrderItemOut(ORMModel):
    id: int
    name: str
    sku: str | None
    quantity: int
    total_cents: int
    product_id: int | None


class OrderSummary(ORMModel):
    id: int
    woo_order_id: int
    number: str
    status: str
    currency: str
    total_cents: int
    date_created_gmt: datetime
    customer_id: int | None
    customer_name: str | None = None
    billing_email: str | None
    payment_method_title: str | None
    item_count: int = 0


class OrderDetail(OrderSummary):
    items: list[OrderItemOut]
    total_tax_cents: int
    discount_cents: int
    shipping_cents: int
    date_modified_gmt: datetime | None
    date_paid_gmt: datetime | None
    date_completed_gmt: datetime | None
    billing_first_name: str | None
    billing_last_name: str | None
    billing_city: str | None
    billing_country: str | None
    customer_note: str | None
    last_synced_at: datetime | None
