"""Communication records.

Recording vs sending: the CRM *records* interactions (status logged/draft). The only outbound path is
posting a note to a WooCommerce order, which needs explicit confirmation. A success is stored as
posted_to_woocommerce (live API confirmed) or simulated (demo store). There is no "sent" status,
because there is no e-mail/SMS provider to confirm delivery.
"""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.core.errors import AppError, ConflictError, NotFoundError, UpstreamError
from app.integrations.woocommerce.gateway import WooCommerceError, WooCommerceGateway
from app.models import Communication, Customer, Order, User
from app.models.enums import CommunicationStatus
from app.schemas.engagement import CommunicationCreate, CommunicationUpdate, FollowUpCreate
from app.services.activity import add_activity
from app.services.audit import record_audit, snapshot
from app.services.context import Actor
from app.services.customers import get_customer
from app.services.follow_ups import create_follow_up

CHANNEL_LABELS = {"email": "E-mail", "phone": "Call", "sms": "SMS", "meeting": "Meeting",
                  "internal_note": "Internal note", "woo_order_note": "Order note"}


def list_communications(
    db: Session,
    *,
    customer_id: int | None = None,
    order_id: int | None = None,
    channel: str | None = None,
    status: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[tuple[Communication, str, str | None, str | None]], int]:
    name = (Customer.first_name + " " + Customer.last_name).label("customer_name")
    stmt = (
        select(Communication, name, Order.number, User.full_name)
        .join(Customer, Customer.id == Communication.customer_id)
        .outerjoin(Order, Order.id == Communication.order_id)
        .outerjoin(User, User.id == Communication.created_by_id)
    )
    if customer_id:
        stmt = stmt.where(Communication.customer_id == customer_id)
    if order_id:
        stmt = stmt.where(Communication.order_id == order_id)
    if channel:
        stmt = stmt.where(Communication.channel == channel)
    if status:
        stmt = stmt.where(Communication.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Communication.subject.ilike(like), Communication.body.ilike(like),
                              (Customer.first_name + " " + Customer.last_name).ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(Communication.occurred_at.desc(), Communication.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return [(c, (n or "").strip(), num, by) for c, n, num, by in rows], total


def get_communication(db: Session, communication_id: int) -> Communication:
    comm = db.get(Communication, communication_id)
    if comm is None:
        raise NotFoundError("Communication not found.")
    return comm


def create_communication(db: Session, data: CommunicationCreate, actor: Actor, *, commit: bool = True) -> Communication:
    customer = get_customer(db, data.customer_id)
    if data.order_id is not None:
        order = db.get(Order, data.order_id)
        if order is None or order.customer_id != customer.id:
            raise AppError("The order does not belong to this customer.", code="validation_error")
    comm = Communication(
        customer_id=customer.id,
        order_id=data.order_id,
        channel=data.channel,
        direction=data.direction,
        subject=data.subject,
        body=data.body,
        status=data.status,
        occurred_at=data.occurred_at or utcnow(),
        created_by_id=actor.user_id,
    )
    db.add(comm)
    db.flush()
    verb = "drafted" if data.status == CommunicationStatus.DRAFT.value else "logged"
    title = f": {data.subject}" if data.subject else ""
    add_activity(db, customer.id, "communication_logged",
                 f"{CHANNEL_LABELS.get(data.channel, data.channel)} ({data.direction}) {verb}{title}", actor,
                 details={"communication_id": comm.id}, occurred_at=comm.occurred_at)
    record_audit(db, actor, "communication.created", "communication", comm.id, after=snapshot(comm))
    if data.follow_up is not None:
        create_follow_up(db, FollowUpCreate(customer_id=customer.id, title=data.follow_up.title,
                                            due_at=data.follow_up.due_at), actor,
                         communication_id=comm.id, commit=False)
    if commit:
        db.commit()
    return comm


def update_communication(db: Session, communication_id: int, data: CommunicationUpdate, actor: Actor) -> Communication:
    comm = get_communication(db, communication_id)
    if comm.status in (CommunicationStatus.POSTED_TO_WOOCOMMERCE.value, CommunicationStatus.SIMULATED.value):
        raise ConflictError("This communication was already posted to WooCommerce and can no longer be edited.",
                            code="already_posted")
    before = snapshot(comm)
    for key, value in data.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(comm, key, value)
    record_audit(db, actor, "communication.updated", "communication", comm.id, before=before, after=snapshot(comm))
    db.commit()
    return comm


def post_to_woocommerce(db: Session, gateway: WooCommerceGateway, communication_id: int, *, confirm: bool,
                        customer_note: bool, actor: Actor) -> Communication:
    if not confirm:
        raise AppError("Posting to WooCommerce must be confirmed.", code="confirmation_required")
    comm = get_communication(db, communication_id)
    if comm.status in (CommunicationStatus.POSTED_TO_WOOCOMMERCE.value, CommunicationStatus.SIMULATED.value):
        raise ConflictError("Already posted to WooCommerce.", code="already_posted")
    if comm.order_id is None:
        raise AppError("Link the communication to an order before posting it as an order note.",
                       code="order_required")
    order = db.get(Order, comm.order_id)
    if order is None:
        raise NotFoundError("Linked order not found.")
    before = snapshot(comm)
    text = f"{comm.subject}\n\n{comm.body}" if comm.subject else comm.body
    try:
        note = gateway.create_order_note(order.woo_order_id, text, customer_note)
    except WooCommerceError as exc:
        comm.status = CommunicationStatus.FAILED.value
        comm.error = f"{exc.code}: {exc.message}"[:500]
        record_audit(db, actor, "communication.post_failed", "communication", comm.id, before=before,
                     after=snapshot(comm))
        db.commit()
        raise UpstreamError(f"WooCommerce rejected the order note: {exc.message}", code="woocommerce_error",
                            details={"woo_code": exc.code}) from exc

    simulated = gateway.mode == "demo"
    comm.status = (CommunicationStatus.SIMULATED if simulated else CommunicationStatus.POSTED_TO_WOOCOMMERCE).value
    comm.woo_note_id = note.id
    comm.posted_at = utcnow()
    comm.error = None
    audience = "customer-visible" if customer_note else "private"
    summary = (f"Order note ({audience}) {'simulated on the demo store' if simulated else 'posted to WooCommerce'}"
               f" for order #{order.number}")
    add_activity(db, comm.customer_id, "order_note_posted", summary, actor,
                 details={"communication_id": comm.id, "woo_note_id": note.id, "customer_note": customer_note})
    record_audit(db, actor, "communication.posted_to_woocommerce", "communication", comm.id, before=before,
                 after=snapshot(comm))
    db.commit()
    return comm
