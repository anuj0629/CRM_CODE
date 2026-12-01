from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Column, ForeignKey, Index, Integer, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UTCDateTime, utcnow
from app.models.enums import CustomerSource, LifecycleStage, check_in

if TYPE_CHECKING:
    from app.models.order import Order

customer_tags = Table(
    "customer_tags",
    Base.metadata,
    Column("customer_id", ForeignKey("customers.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    color: Mapped[str] = mapped_column(String(20), default="slate")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Customer(Base):
    """A person the business deals with.

    For WooCommerce-linked customers (woo_customer_id set), profile fields are owned by WooCommerce and
    refreshed by sync; the CRM owns notes, tags, communications and follow-ups.
    """

    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint(check_in("source", CustomerSource), name="ck_customers_source"),
        CheckConstraint(check_in("lifecycle_stage", LifecycleStage), name="ck_customers_lifecycle"),
        Index("ix_customers_name", "last_name", "first_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    woo_customer_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_normalized: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    first_name: Mapped[str] = mapped_column(String(100), default="")
    last_name: Mapped[str] = mapped_column(String(100), default="")
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    phone_normalized: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    company: Mapped[str | None] = mapped_column(String(150), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default=CustomerSource.MANUAL.value)
    lifecycle_stage: Mapped[str] = mapped_column(String(20), default=LifecycleStage.LEAD.value, index=True)

    # Denormalised order metrics (recomputed whenever orders change) for fast sort/filter.
    order_count: Mapped[int] = mapped_column(Integer, default=0)
    total_spent_cents: Mapped[int] = mapped_column(Integer, default=0)
    first_order_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_order_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, index=True)

    woo_date_created: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    woo_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    deleted_in_woo: Mapped[bool] = mapped_column(Boolean, default=False)
    merged_into_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    last_synced_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    tags: Mapped[list[Tag]] = relationship(secondary=customer_tags, lazy="selectin", order_by=Tag.name)
    orders: Mapped[list[Order]] = relationship(back_populates="customer", lazy="select")

    @property
    def full_name(self) -> str:
        name = f"{self.first_name} {self.last_name}".strip()
        return name or (self.email or f"Customer #{self.id}")

    @property
    def is_woo_linked(self) -> bool:
        return self.woo_customer_id is not None
