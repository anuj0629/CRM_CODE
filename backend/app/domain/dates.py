"""Date parsing for WooCommerce payloads.

WooCommerce `*_gmt` fields are ISO-8601 strings *without* an offset (e.g. "2017-03-22T16:28:02") and
represent UTC. We always use the *_gmt variants.
"""

from __future__ import annotations

from datetime import UTC, datetime


def parse_woo_gmt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def to_woo_gmt(value: datetime) -> str:
    """UTC datetime -> WooCommerce query format (used with dates_are_gmt=true)."""
    return value.astimezone(UTC).replace(tzinfo=None, microsecond=0).isoformat()
