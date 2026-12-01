from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.core.logging import redact, request_id_var
from app.models import AuditEvent
from app.services.context import Actor


def snapshot(obj: Any, fields: tuple[str, ...] | None = None) -> dict:
    """JSON-safe dict of an ORM object's column values (for before/after audit records)."""
    cols = fields or tuple(c.key for c in inspect(obj).mapper.column_attrs)
    out: dict[str, Any] = {}
    for key in cols:
        value = getattr(obj, key, None)
        out[key] = value.isoformat() if isinstance(value, datetime) else value
    out.pop("password_hash", None)
    return out


def record_audit(
    db: Session,
    actor: Actor,
    action: str,
    entity_type: str,
    entity_id: object | None = None,
    before: dict | None = None,
    after: dict | None = None,
) -> None:
    """Adds an audit row to the current transaction (committed with the change it describes)."""
    if before is not None and after is not None:
        changed = {k for k in after if before.get(k) != after.get(k)}
        before = {k: before.get(k) for k in changed}
        after = {k: after.get(k) for k in changed}
    db.add(
        AuditEvent(
            actor_type=actor.type.value,
            actor_user_id=actor.user_id,
            action=action,
            entity_type=entity_type,
            entity_id=None if entity_id is None else str(entity_id),
            before=redact(before) if before else None,  # type: ignore[arg-type]
            after=redact(after) if after else None,  # type: ignore[arg-type]
            request_id=request_id_var.get(),
        )
    )
