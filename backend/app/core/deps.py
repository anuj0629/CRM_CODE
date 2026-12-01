"""FastAPI dependencies: settings, gateway, AI provider, current user and role checks."""

from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.ai.base import AIProvider
from app.core.config import Settings
from app.core.database import get_db
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import SESSION_COOKIE, decode_access_token
from app.integrations.woocommerce.gateway import WooCommerceGateway
from app.models import User
from app.models.enums import Role
from app.services.context import Actor


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_gateway(request: Request) -> WooCommerceGateway:
    return request.app.state.woo_gateway


def get_ai_provider(request: Request) -> AIProvider:
    return request.app.state.ai_provider


def get_current_user(request: Request, db: Session = Depends(get_db),
                     settings: Settings = Depends(get_settings_dep)) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    payload = decode_access_token(token, settings.effective_secret_key) if token else None
    if payload is None:
        raise UnauthorizedError("Please sign in.")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise UnauthorizedError("Please sign in.")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.ADMIN.value:
        raise ForbiddenError("This action requires the admin role.")
    return user


def get_actor(user: User = Depends(get_current_user)) -> Actor:
    return Actor.for_user(user)
