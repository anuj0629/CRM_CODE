from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, get_gateway
from app.integrations.woocommerce.gateway import WooCommerceGateway
from app.services.dashboard import dashboard_summary

router = APIRouter(prefix="/dashboard", tags=["dashboard"], dependencies=[Depends(get_current_user)])


@router.get("/summary")
def summary(db: Session = Depends(get_db), gateway: WooCommerceGateway = Depends(get_gateway)) -> dict:
    return dashboard_summary(db, gateway.mode)
