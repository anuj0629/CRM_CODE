from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import Activity
from app.services.context import Actor


def add_activity(
    db: Session,
    customer_id: int,
    type_: str,
    summary: str,
    actor: Actor,
    *,
    details: dict | None = None,
    occurred_at: datetime | None = None,
) -> Activity:
    activity = Activity(
        customer_id=customer_id,
        type=type_,
        summary=summary[:300],
        details=details,
        actor_type=actor.type.value,
        actor_user_id=actor.user_id,
        occurred_at=occurred_at or utcnow(),
    )
    db.add(activity)
    return activity
