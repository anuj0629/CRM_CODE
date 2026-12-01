"""The WooCommerce gateway port. Services depend on this interface only; the live HTTP client and the
demo store are interchangeable implementations (Adapter + Strategy)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Generic, Literal, Protocol, TypeVar

from app.integrations.woocommerce.schemas import WooCustomer, WooOrder, WooOrderNote

T = TypeVar("T")


@dataclass
class WooPage(Generic[T]):
    items: list[T]
    total: int
    total_pages: int


@dataclass
class ConnectionInfo:
    ok: bool
    mode: str
    message: str
    details: dict = field(default_factory=dict)


class WooCommerceError(Exception):
    """A failed WooCommerce call. `code`/`message` mirror the API error body {code, message, data.status}."""

    def __init__(self, code: str, message: str, status: int | None = None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.status = status


class WooCommerceGateway(Protocol):
    mode: Literal["demo", "live"]

    def list_customers(self, page: int, per_page: int) -> WooPage[WooCustomer]: ...

    def get_customer(self, customer_id: int) -> WooCustomer: ...

    def list_orders(
        self, page: int, per_page: int, modified_after: datetime | None = None
    ) -> WooPage[WooOrder]: ...

    def get_order(self, order_id: int) -> WooOrder: ...

    def create_order_note(self, order_id: int, note: str, customer_note: bool) -> WooOrderNote: ...

    def check_connection(self) -> ConnectionInfo: ...
