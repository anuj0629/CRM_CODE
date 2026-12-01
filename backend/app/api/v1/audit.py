from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin
from app.models import AuditEvent, User
from app.schemas.common import ORMModel, Page

router = APIRouter(prefix="/audit", tags=["audit"], dependencies=[Depends(require_admin)])


class AuditOut(ORMModel):
    id: int
    actor_type: str
    actor_user_id: int | None
    actor_name: str | None = None
    action: str
    entity_type: str
    entity_id: str | None
    before: dict | None
    after: dict | None
    request_id: str | None
    created_at: datetime


@router.get("", response_model=Page[AuditOut])
def list_audit(db: Session = Depends(get_db), entity_type: str | None = None, entity_id: str | None = None,
               action: str | None = None, page: int = Query(1, ge=1),
               page_size: int = Query(50, ge=1, le=200)) -> Page[AuditOut]:
    stmt = select(AuditEvent, User.full_name).outerjoin(User, User.id == AuditEvent.actor_user_id)
    if entity_type:
        stmt = stmt.where(AuditEvent.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditEvent.entity_id == entity_id)
    if action:
        stmt = stmt.where(AuditEvent.action.like(f"{action}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    items = []
    for event, name in rows:
        out = AuditOut.model_validate(event)
        out.actor_name = name
        items.append(out)
    return Page(items=items, page=page, page_size=page_size, total=total)
