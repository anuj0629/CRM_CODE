"""Password hashing (Argon2 via pwdlib) and signed session tokens (JWT, HS256)."""

from __future__ import annotations

from datetime import timedelta

import jwt
from pwdlib import PasswordHash

from app.core.database import utcnow

SESSION_COOKIE = "crm_session"
_ALGORITHM = "HS256"
_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password, password_hash)
    except Exception:  # malformed hash -> treat as mismatch
        return False


def create_access_token(user_id: int, role: str, secret: str, minutes: int) -> str:
    now = utcnow()
    payload = {"sub": str(user_id), "role": role, "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, secret, algorithm=_ALGORITHM)


def decode_access_token(token: str, secret: str) -> dict | None:
    try:
        return jwt.decode(token, secret, algorithms=[_ALGORITHM], options={"require": ["sub", "exp"]})
    except jwt.PyJWTError:
        return None
