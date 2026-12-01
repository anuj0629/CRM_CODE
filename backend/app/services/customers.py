"""Customer management: CRUD, search/filter/sort, tags, duplicate detection and merging."""

from __future__ import annotations

from typing import Literal

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.domain.duplicates import CandidateCustomer, find_duplicates, score_pair
from app.domain.normalize import matching_email, normalize_email, normalize_name, normalize_phone
from app.models import (
    Activity,
    AIProposal,
    Communication,
    Customer,
    FollowUp,
    Order,
    Tag,
)
from app.models.enums import CustomerSource, FollowUpStatus
from app.schemas.customers import CustomerCreate, CustomerUpdate, DuplicateHint, TagCreate
from app.services.activity import add_activity
from app.services.audit import record_audit, snapshot
from app.services.context import Actor
from app.services.metrics import recompute_customer_metrics

# Profile fields WooCommerce owns for linked customers (refreshed by sync, read-only in the CRM).
WOO_OWNED_FIELDS = ("first_name", "last_name", "email", "phone", "company", "city", "country")
SortField = Literal["name", "created_at", "last_order_at", "total_spent", "order_count"]


def _active() -> object:
    return Customer.merged_into_id.is_(None)


def list_customers(
    db: Session,
    *,
    q: str | None = None,
    stage: str | None = None,
    source: str | None = None,
    tag_id: int | None = None,
    country: str | None = None,
    sort: SortField = "name",
    order: Literal["asc", "desc"] = "asc",
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[Customer], int]:
    stmt = select(Customer).where(_active())
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.first_name.ilike(like),
                Customer.last_name.ilike(like),
                (Customer.first_name + " " + Customer.last_name).ilike(like),
                Customer.email.ilike(like),
                Customer.company.ilike(like),
                Customer.phone.ilike(like),
            )
        )
    if stage:
        stmt = stmt.where(Customer.lifecycle_stage == stage)
    if source:
        stmt = stmt.where(Customer.source == source)
    if country:
        stmt = stmt.where(Customer.country == country.upper())
    if tag_id:
        stmt = stmt.where(Customer.tags.any(Tag.id == tag_id))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    columns = {
        "name": (Customer.last_name, Customer.first_name),
        "created_at": (Customer.created_at,),
        "last_order_at": (Customer.last_order_at,),
        "total_spent": (Customer.total_spent_cents,),
        "order_count": (Customer.order_count,),
    }[sort]
    ordering = []
    if sort == "last_order_at":
        ordering.append(Customer.last_order_at.is_(None))  # NULLs last in both directions
    ordering += [c.desc() if order == "desc" else c.asc() for c in columns]
    ordering.append(Customer.id.asc())
    rows = db.scalars(stmt.order_by(*ordering).offset((page - 1) * page_size).limit(page_size)).all()
    return list(rows), total


def get_customer(db: Session, customer_id: int) -> Customer:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise NotFoundError("Customer not found.")
    if customer.merged_into_id is not None:
        raise NotFoundError("This customer was merged into another record.",
                            details={"merged_into_id": customer.merged_into_id})
    return customer


def open_follow_up_count(db: Session, customer_id: int) -> int:
    return db.scalar(
        select(func.count(FollowUp.id)).where(
            FollowUp.customer_id == customer_id, FollowUp.status == FollowUpStatus.OPEN.value
        )
    ) or 0


def duplicate_hints(db: Session, *, email: str | None, phone: str | None, first_name: str, last_name: str,
                    city: str | None, exclude_id: int | None = None, threshold: int = 50) -> list[DuplicateHint]:
    """Possible duplicates of a (new or edited) customer, using indexed lookups as blocking keys."""
    conditions = []
    if (p := normalize_phone(phone)) is not None:
        conditions.append(Customer.phone_normalized.like(f"%{p[-9:]}"))
    if (m := matching_email(email)) is not None:
        local = m.split("@", 1)[0]
        conditions.append(Customer.email_normalized.like(f"{local}%"))
    if last_name.strip():
        conditions.append(func.lower(Customer.last_name) == last_name.strip().lower())
    if not conditions:
        return []
    stmt = select(Customer).where(_active(), or_(*conditions)).limit(200)
    if exclude_id is not None:
        stmt = stmt.where(Customer.id != exclude_id)
    probe = CandidateCustomer(id=0, email=email, phone=phone, first_name=first_name, last_name=last_name, city=city)
    hints = []
    for c in db.scalars(stmt):
        score, reasons = score_pair(probe, _candidate(c))
        if score >= threshold:
            hints.append(DuplicateHint(customer_id=c.id, full_name=c.full_name, email=c.email, score=score,
                                       reasons=reasons))
    return sorted(hints, key=lambda h: -h.score)[:5]


def create_customer(db: Session, data: CustomerCreate, actor: Actor) -> tuple[Customer, list[DuplicateHint]]:
    email_norm = normalize_email(data.email)
    if email_norm:
        existing = db.scalar(select(Customer).where(Customer.email_normalized == email_norm))
        if existing is not None:
            raise ConflictError(
                "A customer with this e-mail already exists.",
                code="duplicate_email",
                details={"existing_customer_id": existing.merged_into_id or existing.id},
            )
    hints = duplicate_hints(db, email=data.email, phone=data.phone, first_name=data.first_name,
                            last_name=data.last_name, city=data.city)
    customer = Customer(
        first_name=data.first_name,
        last_name=data.last_name,
        email=data.email,
        email_normalized=email_norm,
        phone=data.phone,
        phone_normalized=normalize_phone(data.phone),
        company=data.company,
        city=data.city,
        country=data.country,
        notes=data.notes,
        source=CustomerSource.MANUAL.value,
    )
    if data.tag_ids:
        customer.tags = list(db.scalars(select(Tag).where(Tag.id.in_(data.tag_ids))))
    db.add(customer)
    db.flush()
    add_activity(db, customer.id, "customer_created", "Customer created in the CRM", actor)
    record_audit(db, actor, "customer.created", "customer", customer.id, after=snapshot(customer))
    db.commit()
    return customer, hints


def update_customer(db: Session, customer_id: int, data: CustomerUpdate, actor: Actor) -> Customer:
    customer = get_customer(db, customer_id)
    changes = data.model_dump(exclude_unset=True)
    if customer.is_woo_linked:
        locked = sorted(k for k in changes if k in WOO_OWNED_FIELDS and changes[k] != getattr(customer, k))
        if locked:
            raise ConflictError(
                "These fields are managed in WooCommerce for this customer: " + ", ".join(locked),
                code="woocommerce_owned_field",
                details={"fields": locked},
            )
    if "first_name" in changes and not changes["first_name"]:
        raise AppError("First name cannot be empty.", code="validation_error")
    before = snapshot(customer)
    if "email" in changes:
        email_norm = normalize_email(changes["email"])
        if email_norm and email_norm != customer.email_normalized:
            clash = db.scalar(select(Customer.id).where(Customer.email_normalized == email_norm,
                                                       Customer.id != customer.id))
            if clash:
                raise ConflictError("Another customer already uses this e-mail.", code="duplicate_email",
                                    details={"existing_customer_id": clash})
        customer.email_normalized = email_norm
    if "phone" in changes:
        customer.phone_normalized = normalize_phone(changes["phone"])
    for key, value in changes.items():
        setattr(customer, key, value)
    after = snapshot(customer)
    if before != after:
        changed = sorted(k for k in after if before.get(k) != after.get(k) and k != "updated_at")
        add_activity(db, customer.id, "customer_updated", "Profile updated: " + ", ".join(changed), actor)
        record_audit(db, actor, "customer.updated", "customer", customer.id, before=before, after=after)
    db.commit()
    return customer


# ---------------------------------------------------------------- tags
def list_tags(db: Session) -> list[Tag]:
    return list(db.scalars(select(Tag).order_by(Tag.name)))


def create_tag(db: Session, data: TagCreate, actor: Actor) -> Tag:
    if db.scalar(select(Tag.id).where(func.lower(Tag.name) == data.name.lower())):
        raise ConflictError("A tag with this name already exists.", code="duplicate_tag")
    tag = Tag(name=data.name, color=data.color)
    db.add(tag)
    db.flush()
    record_audit(db, actor, "tag.created", "tag", tag.id, after={"name": tag.name, "color": tag.color})
    db.commit()
    return tag


def add_tag(db: Session, customer_id: int, tag_id: int, actor: Actor, *, commit: bool = True) -> Customer:
    customer = get_customer(db, customer_id)
    tag = db.get(Tag, tag_id)
    if tag is None:
        raise NotFoundError("Tag not found.")
    if tag not in customer.tags:
        customer.tags.append(tag)
        add_activity(db, customer.id, "tag_added", f"Tagged “{tag.name}”", actor)
        record_audit(db, actor, "customer.tag_added", "customer", customer.id, after={"tag": tag.name})
    if commit:
        db.commit()
    return customer


def remove_tag(db: Session, customer_id: int, tag_id: int, actor: Actor) -> Customer:
    customer = get_customer(db, customer_id)
    tag = db.get(Tag, tag_id)
    if tag is not None and tag in customer.tags:
        customer.tags.remove(tag)
        add_activity(db, customer.id, "tag_removed", f"Removed tag “{tag.name}”", actor)
        record_audit(db, actor, "customer.tag_removed", "customer", customer.id, before={"tag": tag.name})
    db.commit()
    return customer


# ---------------------------------------------------------------- timeline
def list_activities(db: Session, customer_id: int, page: int, page_size: int) -> tuple[list[Activity], int]:
    get_customer(db, customer_id)
    base = select(Activity).where(Activity.customer_id == customer_id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(
        base.order_by(Activity.occurred_at.desc(), Activity.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(rows), total


# ---------------------------------------------------------------- duplicates & merge
def _candidate(c: Customer) -> CandidateCustomer:
    return CandidateCustomer(id=c.id, email=c.email, phone=c.phone, first_name=c.first_name, last_name=c.last_name,
                             city=c.city, woo_customer_id=c.woo_customer_id)


def list_duplicate_pairs(db: Session, threshold: int = 50) -> list[tuple[int, list[str], Customer, Customer]]:
    customers = list(db.scalars(select(Customer).where(_active())))
    by_id = {c.id: c for c in customers}
    matches = find_duplicates([_candidate(c) for c in customers], threshold=threshold)
    return [(m.score, m.reasons, by_id[m.a_id], by_id[m.b_id]) for m in matches]


def merge_customers(db: Session, primary_id: int, duplicate_id: int, actor: Actor, settings: Settings) -> Customer:
    if primary_id == duplicate_id:
        raise AppError("Cannot merge a customer into itself.", code="invalid_merge")
    primary = get_customer(db, primary_id)
    duplicate = get_customer(db, duplicate_id)
    if primary.is_woo_linked and duplicate.is_woo_linked:
        raise ConflictError("Both records are separate WooCommerce accounts and cannot be merged in the CRM.",
                            code="both_woocommerce_linked")
    if duplicate.is_woo_linked:
        raise ConflictError("Keep the WooCommerce-linked record as the primary customer.",
                            code="woocommerce_record_must_be_primary")

    before = {"primary": snapshot(primary), "duplicate": snapshot(duplicate)}
    for model in (Order, Communication, FollowUp, Activity, AIProposal):
        db.execute(update(model).where(model.customer_id == duplicate.id).values(customer_id=primary.id))
    for tag in list(duplicate.tags):
        if tag not in primary.tags:
            primary.tags.append(tag)
    if not primary.is_woo_linked:  # fill gaps only on CRM-owned profiles
        for key in ("phone", "company", "city", "country"):
            if not getattr(primary, key) and getattr(duplicate, key):
                setattr(primary, key, getattr(duplicate, key))
        primary.phone_normalized = normalize_phone(primary.phone)
        if not primary.email and duplicate.email:
            primary.email = duplicate.email
            primary.email_normalized = duplicate.email_normalized
    if duplicate.notes:
        primary.notes = ((primary.notes or "") + f"\n\n[Merged from {duplicate.full_name}] {duplicate.notes}").strip()

    duplicate.merged_into_id = primary.id
    duplicate.email_normalized = None  # frees the unique key
    duplicate.tags = []
    db.flush()
    recompute_customer_metrics(db, [primary.id], settings)
    add_activity(db, primary.id, "customer_merged",
                 f"Merged duplicate record “{duplicate.full_name}” (#{duplicate.id}) into this customer",
                 actor, details={"duplicate_id": duplicate.id})
    record_audit(db, actor, "customer.merged", "customer", primary.id, before=before,
                 after={"primary_id": primary.id, "duplicate_id": duplicate.id})
    db.commit()
    return primary


def name_key(c: Customer) -> str:
    return normalize_name(c.full_name)
