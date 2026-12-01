from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.core.errors import AppError, NotFoundError
from app.models import Customer, FollowUp, User
from app.models.enums import FollowUpStatus
from app.schemas.engagement import FollowUpCreate, FollowUpUpdate
from app.services.activity import add_activity
from app.services.audit import record_audit, snapshot
from app.services.context import Actor
from app.services.customers import get_customer

DueFilter = Literal["overdue", "today", "upcoming", "all"]


def list_follow_ups(
    db: Session,
    *,
    status: str | None = "open",
    due: DueFilter = "all",
    customer_id: int | None = None,
    assigned_to_id: int | None = None,
    page: int = 1,
    page_size: int = 25,
    now: datetime | None = None,
) -> tuple[list[tuple[FollowUp, str, str | None]], int]:
    now = now or utcnow()
    start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_today = start_today + timedelta(days=1)
    name = (Customer.first_name + " " + Customer.last_name).label("customer_name")
    stmt = (
        select(FollowUp, name, User.full_name)
        .join(Customer, Customer.id == FollowUp.customer_id)
        .outerjoin(User, User.id == FollowUp.assigned_to_id)
    )
    if status:
        stmt = stmt.where(FollowUp.status == status)
    if customer_id:
        stmt = stmt.where(FollowUp.customer_id == customer_id)
    if assigned_to_id:
        stmt = stmt.where(FollowUp.assigned_to_id == assigned_to_id)
    if due == "overdue":
        stmt = stmt.where(FollowUp.due_at < now, FollowUp.status == FollowUpStatus.OPEN.value)
    elif due == "today":
        stmt = stmt.where(FollowUp.due_at >= start_today, FollowUp.due_at < end_today)
    elif due == "upcoming":
        stmt = stmt.where(FollowUp.due_at >= end_today)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(FollowUp.due_at.asc(), FollowUp.id.asc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return [(f, (n or "").strip(), a) for f, n, a in rows], total


def get_follow_up(db: Session, follow_up_id: int) -> FollowUp:
    fu = db.get(FollowUp, follow_up_id)
    if fu is None:
        raise NotFoundError("Follow-up not found.")
    return fu


def create_follow_up(db: Session, data: FollowUpCreate, actor: Actor, *, source: str = "manual",
                     communication_id: int | None = None, commit: bool = True) -> FollowUp:
    customer = get_customer(db, data.customer_id)
    assignee = data.assigned_to_id or actor.user_id
    if assignee is not None and db.get(User, assignee) is None:
        raise AppError("Assigned user does not exist.", code="validation_error")
    fu = FollowUp(
        customer_id=customer.id,
        communication_id=communication_id,
        title=data.title.strip(),
        notes=data.notes,
        due_at=data.due_at,
        source=source,
        assigned_to_id=assignee,
        created_by_id=actor.user_id,
    )
    db.add(fu)
    db.flush()
    label = "AI-suggested follow-up" if source == "ai" else "Follow-up"
    add_activity(db, customer.id, "follow_up_created",
                 f"{label} scheduled: {fu.title} (due {fu.due_at:%d %b %Y})", actor)
    record_audit(db, actor, "follow_up.created", "follow_up", fu.id, after=snapshot(fu))
    if commit:
        db.commit()
    return fu


def update_follow_up(db: Session, follow_up_id: int, data: FollowUpUpdate, actor: Actor) -> FollowUp:
    fu = get_follow_up(db, follow_up_id)
    before = snapshot(fu)
    changes = data.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(fu, key, value)
    if changes.get("status") == FollowUpStatus.DONE.value and before["status"] != FollowUpStatus.DONE.value:
        fu.completed_at = utcnow()
        add_activity(db, fu.customer_id, "follow_up_completed", f"Follow-up completed: {fu.title}", actor)
    elif changes.get("status") == FollowUpStatus.OPEN.value:
        fu.completed_at = None
    record_audit(db, actor, "follow_up.updated", "follow_up", fu.id, before=before, after=snapshot(fu))
    db.commit()
    return fu
