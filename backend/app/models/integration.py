"""WooCommerce integration bookkeeping: sync jobs, per-item errors, cursors and the webhook inbox."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UTCDateTime, utcnow
from app.models.enums import SyncStatus, check_in


class SyncJob(Base):
    __tablename__ = "sync_jobs"
    __table_args__ = (CheckConstraint(check_in("status", SyncStatus), name="ck_syncjob_status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))  # full | customers | orders
    trigger: Mapped[str] = mapped_column(String(20))  # manual | initial | webhook
    mode: Mapped[str] = mapped_column(String(10))  # demo | live
    status: Mapped[str] = mapped_column(String(20), default=SyncStatus.RUNNING.value, index=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    triggered_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    errors: Mapped[list[SyncError]] = relationship(
        back_populates="job", cascade="all, delete-orphan", lazy="select"
    )


class SyncError(Base):
    __tablename__ = "sync_errors"

    id: Mapped[int] = mapped_column(primary_key=True)
    sync_job_id: Mapped[int] = mapped_column(ForeignKey("sync_jobs.id", ondelete="CASCADE"), index=True)
    resource: Mapped[str] = mapped_column(String(20))
    woo_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    job: Mapped[SyncJob] = relationship(back_populates="errors")


class IntegrationState(Base):
    """Small key/value store, e.g. the incremental order-sync cursor."""

    __tablename__ = "integration_state"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class WebhookEvent(Base):
    """Inbox for verified WooCommerce webhooks. The unique key makes redelivery harmless."""

    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint("topic", "resource_id", "woo_modified_gmt", name="uq_webhook_dedupe"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    topic: Mapped[str] = mapped_column(String(50))
    resource: Mapped[str] = mapped_column(String(20))
    resource_id: Mapped[int] = mapped_column(Integer)
    woo_modified_gmt: Mapped[str] = mapped_column(String(40), default="")
    delivery_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="received")  # received|processed|failed
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
