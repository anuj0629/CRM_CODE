from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models import User

# Verifying against a dummy hash when the user does not exist keeps response times similar,
# so login timing does not reveal which e-mail addresses have accounts.
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None:
        verify_password(password, _DUMMY_HASH)
        return None
    if not user.is_active or not verify_password(password, user.password_hash):
        return None
    return user


def ensure_user(db: Session, email: str, full_name: str, password: str, role: str) -> tuple[User, bool]:
    """Create the user if missing. Returns (user, created). Never overwrites an existing password."""
    existing = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
    if existing is not None:
        return existing, False
    user = User(email=email, full_name=full_name, password_hash=hash_password(password), role=role)
    db.add(user)
    db.flush()
    return user, True
