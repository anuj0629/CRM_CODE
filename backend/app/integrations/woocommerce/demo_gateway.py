"""Demo WooCommerce store backed by synthetic JSON fixtures shaped exactly like REST v3 responses.

Used when WOO_MODE=demo (the default) so the CRM can be demonstrated without a live store or credentials.
All data is clearly labelled as demo data in the UI.

Fixture dates are stored relative to an anchor date (manifest.json) and shifted to "today" on load, so
lifecycle stages (new / active / at risk ...) stay realistic no matter when the demo is run.
"""

from __future__ import annotations

import copy
import json
import random
import threading
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

from app.core.database import utcnow
from app.domain.dates import parse_woo_gmt, to_woo_gmt
from app.integrations.woocommerce.gateway import ConnectionInfo, WooCommerceError, WooPage
from app.integrations.woocommerce.schemas import WooCustomer, WooOrder, WooOrderNote

_DATE_FIELDS = ("date_created_gmt", "date_modified_gmt", "date_paid_gmt", "date_completed_gmt")


class DemoWooGateway:
    mode: Literal["demo", "live"] = "demo"

    def __init__(self, fixtures_dir: Path, now: Callable[[], datetime] = utcnow):
        self._now = now
        self._lock = threading.Lock()
        manifest = json.loads((fixtures_dir / "manifest.json").read_text(encoding="utf-8"))
        anchor = date.fromisoformat(manifest["anchor_date"])
        shift = timedelta(days=(now().date() - anchor).days)
        customers = json.loads((fixtures_dir / "customers.json").read_text(encoding="utf-8"))
        orders = json.loads((fixtures_dir / "orders.json").read_text(encoding="utf-8"))
        self._customers: dict[int, dict] = {c["id"]: self._shift(c, shift) for c in customers}
        self._orders: dict[int, dict] = {o["id"]: self._shift(o, shift) for o in orders}
        self._products = manifest.get("products", [])
        self._next_note_id = 9000
        self._rng = random.Random(7)  # noqa: S311 - demo data only, not security related

    @staticmethod
    def _shift(record: dict, shift: timedelta) -> dict:
        out = copy.deepcopy(record)
        for f in _DATE_FIELDS:
            parsed = parse_woo_gmt(out.get(f))
            if parsed is not None:
                out[f] = to_woo_gmt(parsed + shift)
        return out

    @staticmethod
    def _paginate(items: list[dict], page: int, per_page: int) -> tuple[list[dict], int, int]:
        total = len(items)
        total_pages = max(1, -(-total // per_page))
        start = (page - 1) * per_page
        return items[start:start + per_page], total, total_pages

    # ------------------------------------------------------------------ gateway API
    def list_customers(self, page: int, per_page: int) -> WooPage[WooCustomer]:
        with self._lock:
            ordered = [self._customers[k] for k in sorted(self._customers)]
        chunk, total, pages = self._paginate(ordered, page, per_page)
        return WooPage([WooCustomer.model_validate(c) for c in chunk], total, pages)

    def get_customer(self, customer_id: int) -> WooCustomer:
        with self._lock:
            data = self._customers.get(customer_id)
        if data is None:
            raise WooCommerceError("woocommerce_rest_invalid_id", "Invalid ID.", 404)
        return WooCustomer.model_validate(data)

    def list_orders(self, page: int, per_page: int, modified_after: datetime | None = None) -> WooPage[WooOrder]:
        with self._lock:
            orders = list(self._orders.values())
        if modified_after is not None:
            orders = [o for o in orders if (parse_woo_gmt(o.get("date_modified_gmt")) or datetime.min.replace(
                tzinfo=UTC)) > modified_after]
            orders.sort(key=lambda o: o.get("date_modified_gmt") or "")
        else:
            orders.sort(key=lambda o: o["id"])
        chunk, total, pages = self._paginate(orders, page, per_page)
        return WooPage([WooOrder.model_validate(o) for o in chunk], total, pages)

    def get_order(self, order_id: int) -> WooOrder:
        with self._lock:
            data = self._orders.get(order_id)
        if data is None:
            raise WooCommerceError("woocommerce_rest_shop_order_invalid_id", "Invalid ID.", 404)
        return WooOrder.model_validate(data)

    def create_order_note(self, order_id: int, note: str, customer_note: bool) -> WooOrderNote:
        """Simulated: nothing leaves the machine and no customer is notified."""
        self.get_order(order_id)
        with self._lock:
            self._next_note_id += 1
            note_id = self._next_note_id
        return WooOrderNote(id=note_id, note=note, customer_note=customer_note,
                            date_created_gmt=to_woo_gmt(self._now()))

    def check_connection(self) -> ConnectionInfo:
        return ConnectionInfo(ok=True, mode=self.mode,
                              message="Demo store with synthetic data (no real WooCommerce store involved).",
                              details={"customers_total": len(self._customers), "orders_total": len(self._orders)})

    # ------------------------------------------------------------------ demo-only helpers
    def simulate_new_order(self) -> WooOrder:
        """Add a new order "placed just now" so incremental sync and webhooks can be demonstrated."""
        with self._lock:
            customer = self._customers[self._rng.choice(sorted(self._customers))]
            product = self._rng.choice(self._products) if self._products else {"id": 1, "name": "Demo item",
                                                                                 "price": "25.00", "sku": "DEMO"}
            qty = self._rng.randint(1, 3)
            line_total = f"{float(product['price']) * qty:.2f}"
            new_id = max(self._orders) + 1
            now = to_woo_gmt(self._now())
            order = {
                "id": new_id, "number": str(new_id), "status": "processing", "currency": "USD",
                "date_created_gmt": now, "date_modified_gmt": now, "date_paid_gmt": now,
                "date_completed_gmt": None, "total": line_total, "total_tax": "0.00",
                "discount_total": "0.00", "shipping_total": "0.00", "customer_id": customer["id"],
                "customer_note": "", "billing": copy.deepcopy(customer["billing"]),
                "shipping": copy.deepcopy(customer.get("shipping", {})),
                "payment_method_title": "Credit card",
                "line_items": [{"id": new_id * 10, "name": product["name"], "product_id": product["id"],
                                "variation_id": 0, "quantity": qty, "total": line_total, "sku": product["sku"]}],
            }
            self._orders[new_id] = order
        return WooOrder.model_validate(order)
