from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UTCDateTime

if TYPE_CHECKING:
    from app.models.customer import Customer


class Order(Base):
    """Read-only local copy of a WooCommerce order. WooCommerce is the source of truth."""

    __tablename__ = "orders"
    __table_args__ = (Index("ix_orders_customer_date", "customer_id", "date_created_gmt"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    woo_order_id: Mapped[int] = mapped_column(Integer, unique=True)
    number: Mapped[str] = mapped_column(String(40))
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    woo_customer_id: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), index=True)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    total_cents: Mapped[int] = mapped_column(Integer, default=0)
    total_tax_cents: Mapped[int] = mapped_column(Integer, default=0)
    discount_cents: Mapped[int] = mapped_column(Integer, default=0)
    shipping_cents: Mapped[int] = mapped_column(Integer, default=0)
    payment_method_title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    billing_email: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    billing_first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    billing_last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    billing_city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    billing_country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    customer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    date_created_gmt: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    date_modified_gmt: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    date_paid_gmt: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    date_completed_gmt: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    woo_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    customer: Mapped[Customer | None] = relationship(back_populates="orders")
    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin", order_by="OrderItem.id"
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    woo_line_item_id: Mapped[int] = mapped_column(Integer)
    product_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    variation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    name: Mapped[str] = mapped_column(String(255))
    sku: Mapped[str | None] = mapped_column(String(100), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    total_cents: Mapped[int] = mapped_column(Integer, default=0)

    order: Mapped[Order] = relationship(back_populates="items")
