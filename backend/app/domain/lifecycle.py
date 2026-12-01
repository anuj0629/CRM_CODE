"""Customer lifecycle segmentation from order history (pure function)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.models.enums import LifecycleStage


@dataclass(frozen=True)
class LifecycleThresholds:
    new_days: int = 30
    active_days: int = 90
    at_risk_days: int = 180
    loyal_min_orders: int = 3


def compute_lifecycle(
    order_count: int,
    first_order_at: datetime | None,
    last_order_at: datetime | None,
    now: datetime,
    thresholds: LifecycleThresholds = LifecycleThresholds(),  # noqa: B008 - frozen dataclass
) -> LifecycleStage:
    """
    lead     - no counted orders
    lapsed   - last order more than `at_risk_days` ago
    at_risk  - last order between `active_days` and `at_risk_days` ago
    loyal    - at least `loyal_min_orders` orders and still active
    new      - first order within `new_days`
    active   - ordered within `active_days`
    """
    if order_count <= 0 or last_order_at is None:
        return LifecycleStage.LEAD
    days_since_last = (now - last_order_at).days
    days_since_first = (now - (first_order_at or last_order_at)).days
    if days_since_last > thresholds.at_risk_days:
        return LifecycleStage.LAPSED
    if days_since_last > thresholds.active_days:
        return LifecycleStage.AT_RISK
    if order_count >= thresholds.loyal_min_orders:
        return LifecycleStage.LOYAL
    if days_since_first <= thresholds.new_days:
        return LifecycleStage.NEW
    return LifecycleStage.ACTIVE
