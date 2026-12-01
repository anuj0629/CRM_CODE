from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db, utcnow
from app.core.deps import get_actor, get_current_user
from app.models import Customer, FollowUp, User
from app.schemas.common import Page
from app.schemas.engagement import FollowUpCreate, FollowUpOut, FollowUpUpdate
from app.services import follow_ups as service
from app.services.context import Actor

router = APIRouter(prefix="/follow-ups", tags=["follow-ups"], dependencies=[Depends(get_current_user)])


def to_out(fu: FollowUp, customer_name: str | None, assignee: str | None) -> FollowUpOut:
    out = FollowUpOut.model_validate(fu)
    out.customer_name, out.assigned_to_name = customer_name, assignee
    out.is_overdue = fu.status == "open" and fu.due_at < utcnow()
    return out


def to_out_db(db: Session, fu: FollowUp) -> FollowUpOut:
    customer = db.get(Customer, fu.customer_id)
    user = db.get(User, fu.assigned_to_id) if fu.assigned_to_id else None
    return to_out(fu, customer.full_name if customer else None, user.full_name if user else None)


@router.get("", response_model=Page[FollowUpOut])
def list_follow_ups(
    db: Session = Depends(get_db),
    status: Literal["open", "done", "cancelled", "all"] = "open",
    due: Literal["overdue", "today", "upcoming", "all"] = "all",
    customer_id: int | None = None,
    mine: bool = False,
    user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> Page[FollowUpOut]:
    rows, total = service.list_follow_ups(db, status=None if status == "all" else status, due=due,
                                          customer_id=customer_id, assigned_to_id=user.id if mine else None,
                                          page=page, page_size=page_size)
    return Page(items=[to_out(f, n, a) for f, n, a in rows], page=page, page_size=page_size, total=total)


@router.post("", response_model=FollowUpOut, status_code=201)
def create_follow_up(body: FollowUpCreate, db: Session = Depends(get_db),
                     actor: Actor = Depends(get_actor)) -> FollowUpOut:
    return to_out_db(db, service.create_follow_up(db, body, actor))


@router.patch("/{follow_up_id}", response_model=FollowUpOut)
def update_follow_up(follow_up_id: int, body: FollowUpUpdate, db: Session = Depends(get_db),
                     actor: Actor = Depends(get_actor)) -> FollowUpOut:
    return to_out_db(db, service.update_follow_up(db, follow_up_id, body, actor))
