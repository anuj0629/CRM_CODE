from __future__ import annotations

from dataclasses import dataclass

from app.models.enums import ActorType


@dataclass(frozen=True)
class Actor:
    """Who is performing an action. Recorded on every audit event and timeline entry."""

    type: ActorType
    user_id: int | None = None
    role: str | None = None

    @classmethod
    def for_user(cls, user) -> Actor:
        return cls(ActorType.USER, user.id, user.role)


SYNC_ACTOR = Actor(ActorType.SYNC)
SYSTEM_ACTOR = Actor(ActorType.SYSTEM)
