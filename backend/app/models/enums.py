"""Allowed values for enumerated columns. Also used by Pydantic schemas and DB check constraints."""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    STAFF = "staff"


class CustomerSource(StrEnum):
    WOOCOMMERCE = "woocommerce"
    GUEST_ORDER = "guest_order"
    MANUAL = "manual"


class LifecycleStage(StrEnum):
    LEAD = "lead"
    NEW = "new"
    ACTIVE = "active"
    LOYAL = "loyal"
    AT_RISK = "at_risk"
    LAPSED = "lapsed"


class OrderStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    ON_HOLD = "on-hold"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"
    FAILED = "failed"
    TRASH = "trash"


# Orders that count as real purchases for metrics and lifecycle.
COUNTED_ORDER_STATUSES = (OrderStatus.PROCESSING, OrderStatus.ON_HOLD, OrderStatus.COMPLETED)


class Channel(StrEnum):
    EMAIL = "email"
    PHONE = "phone"
    SMS = "sms"
    MEETING = "meeting"
    INTERNAL_NOTE = "internal_note"
    WOO_ORDER_NOTE = "woo_order_note"


class Direction(StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"
    INTERNAL = "internal"


class CommunicationStatus(StrEnum):
    """Deliberately has no "sent": the CRM records communications; it has no e-mail/SMS provider.

    posted_to_woocommerce = WooCommerce confirmed the order note was created (API response).
    simulated             = the same action against the demo store (no real store involved).
    """

    LOGGED = "logged"
    DRAFT = "draft"
    POSTED_TO_WOOCOMMERCE = "posted_to_woocommerce"
    SIMULATED = "simulated"
    FAILED = "failed"


class FollowUpStatus(StrEnum):
    OPEN = "open"
    DONE = "done"
    CANCELLED = "cancelled"


class ActorType(StrEnum):
    USER = "user"
    SYNC = "sync"
    AGENT = "agent"
    SYSTEM = "system"


class SyncStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    FAILED = "failed"


class ProposalStatus(StrEnum):
    PENDING = "pending"
    EXECUTED = "executed"
    REJECTED = "rejected"
    FAILED = "failed"


class ProposalAction(StrEnum):
    CREATE_FOLLOW_UP = "create_follow_up"
    ADD_TAG = "add_tag"
    DRAFT_MESSAGE = "draft_message"


def check_in(column: str, enum: type[StrEnum]) -> str:
    values = ", ".join(f"'{v.value}'" for v in enum)
    return f"{column} IN ({values})"
