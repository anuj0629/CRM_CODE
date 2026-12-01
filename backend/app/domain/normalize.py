"""Normalisation used for customer identity (exact) and duplicate detection (fuzzy)."""

from __future__ import annotations

import re
import unicodedata

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_GMAIL_DOMAINS = {"gmail.com", "googlemail.com"}


def normalize_email(email: str | None) -> str | None:
    """Identity key: trimmed + lower-cased. Returns None for empty/invalid input."""
    if not email:
        return None
    value = email.strip().lower()
    return value if _EMAIL_RE.match(value) else None


def matching_email(email: str | None) -> str | None:
    """Looser key for *duplicate detection only* (never identity):
    drops "+tag" suffixes and, for Gmail, dots in the local part."""
    value = normalize_email(email)
    if value is None:
        return None
    local, _, domain = value.partition("@")
    local = local.split("+", 1)[0]
    if domain in _GMAIL_DOMAINS:
        local = local.replace(".", "")
        domain = "gmail.com"
    return f"{local}@{domain}"


def normalize_phone(phone: str | None) -> str | None:
    """Digits only, keeping the last 10 (drops country/trunk prefixes). None if too short."""
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 7:
        return None
    return digits[-10:]


def normalize_name(name: str | None) -> str:
    """Lower-case, accent-free, single-spaced."""
    if not name:
        return ""
    decomposed = unicodedata.normalize("NFKD", name)
    ascii_only = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", ascii_only).strip().lower()


def normalize_country(country: str | None) -> str | None:
    if not country:
        return None
    value = country.strip().upper()
    return value if len(value) == 2 and value.isalpha() else None
