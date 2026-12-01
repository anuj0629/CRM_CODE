"""ORM models. Importing this package registers every table on Base.metadata (used by Alembic)."""

from app.models.ai import AIProposal, AIRun
from app.models.audit import AuditEvent
from app.models.customer import Customer, Tag, customer_tags
from app.models.engagement import Activity, Communication, FollowUp
from app.models.integration import IntegrationState, SyncError, SyncJob, WebhookEvent
from app.models.order import Order, OrderItem
from app.models.user import User

__all__ = [
    "AIProposal",
    "AIRun",
    "Activity",
    "AuditEvent",
    "Communication",
    "Customer",
    "FollowUp",
    "IntegrationState",
    "Order",
    "OrderItem",
    "SyncError",
    "SyncJob",
    "Tag",
    "User",
    "WebhookEvent",
    "customer_tags",
]
