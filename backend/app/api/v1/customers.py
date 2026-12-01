from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db
from app.core.deps import get_actor, get_current_user, get_settings_dep, require_admin
from app.models import Customer, User
from app.schemas.common import Page
from app.schemas.customers import (
    ActivityOut,
    CustomerCreate,
    CustomerCreateResult,
    CustomerDetail,
    CustomerSummary,
    CustomerUpdate,
    DuplicatePair,
    MergeRequest,
)
from app.services import customers as service
from app.services.context import Actor

router = APIRouter(prefix="/customers", tags=["customers"], dependencies=[Depends(get_current_user)])


def to_detail(db: Session, customer: Customer) -> CustomerDetail:
    detail = CustomerDetail.model_validate(customer)
    detail.open_follow_ups = service.open_follow_up_count(db, customer.id)
    detail.woo_owned_fields = list(service.WOO_OWNED_FIELDS) if customer.is_woo_linked else []
    return detail


@router.get("", response_model=Page[CustomerSummary])
def list_customers(
    db: Session = Depends(get_db),
    q: str | None = Query(None, max_length=100),
    stage: str | None = None,
    source: str | None = None,
    tag_id: int | None = None,
    country: str | None = Query(None, max_length=2),
    sort: Literal["name", "created_at", "last_order_at", "total_spent", "order_count"] = "name",
    order: Literal["asc", "desc"] = "asc",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> Page[CustomerSummary]:
    rows, total = service.list_customers(db, q=q, stage=stage, source=source, tag_id=tag_id, country=country,
                                         sort=sort, order=order, page=page, page_size=page_size)
    return Page(items=[CustomerSummary.model_validate(c) for c in rows], page=page, page_size=page_size,
                total=total)


@router.post("", response_model=CustomerCreateResult, status_code=201)
def create_customer(body: CustomerCreate, db: Session = Depends(get_db),
                    actor: Actor = Depends(get_actor)) -> CustomerCreateResult:
    customer, hints = service.create_customer(db, body, actor)
    result = CustomerCreateResult(**to_detail(db, customer).model_dump())
    result.possible_duplicates = hints
    return result


@router.get("/duplicates", response_model=list[DuplicatePair])
def duplicates(db: Session = Depends(get_db), min_score: int = Query(50, ge=30, le=100)) -> list[DuplicatePair]:
    return [DuplicatePair(score=s, reasons=r, a=CustomerSummary.model_validate(a), b=CustomerSummary.model_validate(b))
            for s, r, a, b in service.list_duplicate_pairs(db, threshold=min_score)]


@router.get("/{customer_id}", response_model=CustomerDetail)
def get_customer(customer_id: int, db: Session = Depends(get_db)) -> CustomerDetail:
    return to_detail(db, service.get_customer(db, customer_id))


@router.patch("/{customer_id}", response_model=CustomerDetail)
def update_customer(customer_id: int, body: CustomerUpdate, db: Session = Depends(get_db),
                    actor: Actor = Depends(get_actor)) -> CustomerDetail:
    return to_detail(db, service.update_customer(db, customer_id, body, actor))


@router.get("/{customer_id}/activities", response_model=Page[ActivityOut])
def activities(customer_id: int, db: Session = Depends(get_db), page: int = Query(1, ge=1),
               page_size: int = Query(30, ge=1, le=100)) -> Page[ActivityOut]:
    rows, total = service.list_activities(db, customer_id, page, page_size)
    return Page(items=[ActivityOut.model_validate(a) for a in rows], page=page, page_size=page_size, total=total)


@router.post("/{customer_id}/tags/{tag_id}", response_model=CustomerDetail)
def add_tag(customer_id: int, tag_id: int, db: Session = Depends(get_db),
            actor: Actor = Depends(get_actor)) -> CustomerDetail:
    return to_detail(db, service.add_tag(db, customer_id, tag_id, actor))


@router.delete("/{customer_id}/tags/{tag_id}", response_model=CustomerDetail)
def remove_tag(customer_id: int, tag_id: int, db: Session = Depends(get_db),
               actor: Actor = Depends(get_actor)) -> CustomerDetail:
    return to_detail(db, service.remove_tag(db, customer_id, tag_id, actor))


@router.post("/{customer_id}/merge", response_model=CustomerDetail)
def merge(customer_id: int, body: MergeRequest, db: Session = Depends(get_db),
          admin: User = Depends(require_admin), settings: Settings = Depends(get_settings_dep)) -> CustomerDetail:
    merged = service.merge_customers(db, customer_id, body.duplicate_id, Actor.for_user(admin), settings)
    return to_detail(db, merged)
