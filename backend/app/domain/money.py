"""Money handling. WooCommerce sends amounts as decimal strings (e.g. "29.35").

We store integer minor units (cents) to avoid floating-point errors. Assumes 2-decimal currencies.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def to_cents(value: str | int | float | Decimal | None) -> int:
    if value is None or value == "":
        return 0
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid money amount: {value!r}") from exc
    return int(amount * 100)


def from_cents(cents: int) -> str:
    """Cents -> decimal string, e.g. 2935 -> "29.35"."""
    return str((Decimal(cents) / 100).quantize(Decimal("0.01")))
