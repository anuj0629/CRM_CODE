from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_actor, get_current_user, get_gateway
from app.integrations.woocommerce.gateway import WooCommerceGateway
from app.models import Communication, Customer, Order, User
from app.schemas.common import Page
from app.schemas.engagement import CommunicationCreate, CommunicationOut, CommunicationUpdate, PostToWooRequest
from app.services import communications as service
from app.services.context import Actor

router = APIRouter(prefix="/communications", tags=["communications"], dependencies=[Depends(get_current_user)])


def to_out(db: Session, comm: Communication) -> CommunicationOut:
    out = CommunicationOut.model_validate(comm)
    customer = db.get(Customer, comm.customer_id)
    out.customer_name = customer.full_name if customer else None
    if comm.order_id:
        order = db.get(Order, comm.order_id)
        out.order_number = order.number if order else None
    if comm.created_by_id:
        user = db.get(User, comm.created_by_id)
        out.created_by_name = user.full_name if user else None
    return out


@router.get("", response_model=Page[CommunicationOut])
def list_communications(
    db: Session = Depends(get_db),
    customer_id: int | None = None,
    order_id: int | None = None,
    channel: str | None = None,
    status: str | None = None,
    q: str | None = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> Page[CommunicationOut]:
    rows, total = service.list_communications(db, customer_id=customer_id, order_id=order_id, channel=channel,
                                              status=status, q=q, page=page, page_size=page_size)
    items = []
    for c, name, number, by in rows:
        out = CommunicationOut.model_validate(c)
        out.customer_name, out.order_number, out.created_by_name = name, number, by
        items.append(out)
    return Page(items=items, page=page, page_size=page_size, total=total)


@router.post("", response_model=CommunicationOut, status_code=201)
def create_communication(body: CommunicationCreate, db: Session = Depends(get_db),
                         actor: Actor = Depends(get_actor)) -> CommunicationOut:
    return to_out(db, service.create_communication(db, body, actor))


@router.patch("/{communication_id}", response_model=CommunicationOut)
def update_communication(communication_id: int, body: CommunicationUpdate, db: Session = Depends(get_db),
                         actor: Actor = Depends(get_actor)) -> CommunicationOut:
    return to_out(db, service.update_communication(db, communication_id, body, actor))


@router.post("/{communication_id}/post-to-woocommerce", response_model=CommunicationOut)
def post_to_woocommerce(communication_id: int, body: PostToWooRequest, db: Session = Depends(get_db),
                        gateway: WooCommerceGateway = Depends(get_gateway),
                        actor: Actor = Depends(get_actor)) -> CommunicationOut:
    comm = service.post_to_woocommerce(db, gateway, communication_id, confirm=body.confirm,
                                       customer_note=body.customer_note, actor=actor)
    return to_out(db, comm)
