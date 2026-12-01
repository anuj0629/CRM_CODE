from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_actor, get_current_user
from app.models import Tag
from app.schemas.customers import TagCreate, TagOut
from app.services import customers as service
from app.services.context import Actor

router = APIRouter(prefix="/tags", tags=["tags"], dependencies=[Depends(get_current_user)])


@router.get("", response_model=list[TagOut])
def list_tags(db: Session = Depends(get_db)) -> list[Tag]:
    return service.list_tags(db)


@router.post("", response_model=TagOut, status_code=201)
def create_tag(body: TagCreate, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)) -> Tag:
    return service.create_tag(db, body, actor)
