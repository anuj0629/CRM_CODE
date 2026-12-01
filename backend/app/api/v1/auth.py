from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db
from app.core.deps import get_current_user, get_settings_dep
from app.core.errors import UnauthorizedError
from app.core.security import SESSION_COOKIE, create_access_token
from app.models import User
from app.schemas.auth import LoginRequest, UserOut
from app.services.audit import record_audit
from app.services.context import Actor
from app.services.users import authenticate

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db),
          settings: Settings = Depends(get_settings_dep)) -> User:
    user = authenticate(db, body.email, body.password)
    if user is None:
        raise UnauthorizedError("Incorrect e-mail or password.", code="invalid_credentials")
    token = create_access_token(user.id, user.role, settings.effective_secret_key, settings.access_token_minutes)
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", secure=settings.cookie_secure,
                        max_age=settings.access_token_minutes * 60, path="/")
    record_audit(db, Actor.for_user(user), "auth.login", "user", user.id)
    db.commit()
    return user


@router.post("/logout", status_code=204)
def logout(response: Response) -> Response:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user
