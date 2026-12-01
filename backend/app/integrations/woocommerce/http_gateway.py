"""Live WooCommerce REST API v3 client.

- HTTP Basic auth with consumer key/secret, HTTPS only (official docs: plain HTTP needs OAuth 1.0a,
  which this project deliberately does not implement).
- Pagination via the X-WP-Total / X-WP-TotalPages headers.
- Retries 429 / 5xx / network errors with exponential backoff for *idempotent* requests only;
  POST (order notes) is never blindly retried, to avoid duplicate notes.
- Error bodies {code, message, data.status} become WooCommerceError.
- Credentials are never logged.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import datetime
from typing import Literal, TypeVar

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from app.domain.dates import to_woo_gmt
from app.integrations.woocommerce.gateway import ConnectionInfo, WooCommerceError, WooPage
from app.integrations.woocommerce.schemas import WooCustomer, WooOrder, WooOrderNote

logger = logging.getLogger("app.woocommerce")
M = TypeVar("M", bound=BaseModel)


class HttpWooGateway:
    mode: Literal["demo", "live"] = "live"

    def __init__(
        self,
        store_url: str,
        consumer_key: str,
        consumer_secret: str,
        *,
        timeout: float = 15.0,
        max_retries: int = 3,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if not store_url.lower().startswith("https://"):
            raise ValueError("WOO_STORE_URL must use https:// (Basic auth over plain HTTP is not allowed).")
        if not consumer_key or not consumer_secret:
            raise ValueError("WOO_CONSUMER_KEY and WOO_CONSUMER_SECRET are required in live mode.")
        self.store_url = store_url.rstrip("/")
        self._base = f"{self.store_url}/wp-json/wc/v3"
        self._max_retries = max(1, max_retries)
        self._sleep = sleep
        self._client = client or httpx.Client(timeout=timeout)
        self._auth = httpx.BasicAuth(consumer_key, consumer_secret)
        self._headers = {"Accept": "application/json", "User-Agent": "StoreLinkCRM/1.0"}

    # ------------------------------------------------------------------ transport
    def _request(self, method: str, path: str, *, params: dict | None = None, json: dict | None = None,
                 idempotent: bool = True) -> httpx.Response:
        url = f"{self._base}{path}"
        attempts = self._max_retries if idempotent else 1
        for attempt in range(1, attempts + 1):
            try:
                resp = self._client.request(method, url, params=params, json=json, auth=self._auth,
                                            headers=self._headers)
            except httpx.TimeoutException as exc:
                if attempt < attempts:
                    self._backoff(attempt)
                    continue
                raise WooCommerceError("timeout", "WooCommerce did not respond in time.") from exc
            except httpx.TransportError as exc:
                if attempt < attempts:
                    self._backoff(attempt)
                    continue
                raise WooCommerceError("network_error", "Could not reach the WooCommerce store.") from exc

            retryable = resp.status_code == 429 or resp.status_code >= 500
            if retryable and attempt < attempts:
                self._backoff(attempt, resp.headers.get("Retry-After"))
                continue
            if resp.status_code >= 400:
                raise self._to_error(resp)
            return resp
        raise WooCommerceError("unreachable", "Retries exhausted.")  # pragma: no cover

    def _backoff(self, attempt: int, retry_after: str | None = None) -> None:
        delay = 0.5 * (2 ** (attempt - 1))
        if retry_after and retry_after.isdigit():
            delay = min(float(retry_after), 30.0)
        logger.warning("WooCommerce request retry %s in %.1fs", attempt, delay)
        self._sleep(delay)

    @staticmethod
    def _to_error(resp: httpx.Response) -> WooCommerceError:
        code, message = f"http_{resp.status_code}", f"WooCommerce returned HTTP {resp.status_code}."
        try:
            body = resp.json()
            if isinstance(body, dict):
                code = str(body.get("code") or code)
                message = str(body.get("message") or message)
        except ValueError:
            pass
        return WooCommerceError(code, message, resp.status_code)

    @staticmethod
    def _parse(model: type[M], data: object) -> M:
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            raise WooCommerceError("invalid_response", f"Unexpected {model.__name__} payload.") from exc

    def _page(self, model: type[M], path: str, params: dict) -> WooPage[M]:
        resp = self._request("GET", path, params=params)
        try:
            items = TypeAdapter(list[model]).validate_python(resp.json())  # type: ignore[valid-type]
        except (ValueError, ValidationError) as exc:
            raise WooCommerceError("invalid_response", f"Unexpected {path} list payload.") from exc
        total = int(resp.headers.get("X-WP-Total", len(items)) or 0)
        total_pages = int(resp.headers.get("X-WP-TotalPages", 1) or 1)
        return WooPage(items=items, total=total, total_pages=total_pages)

    # ------------------------------------------------------------------ API
    def list_customers(self, page: int, per_page: int) -> WooPage[WooCustomer]:
        params = {"page": page, "per_page": per_page, "orderby": "id", "order": "asc", "role": "all"}
        return self._page(WooCustomer, "/customers", params)

    def get_customer(self, customer_id: int) -> WooCustomer:
        return self._parse(WooCustomer, self._request("GET", f"/customers/{customer_id}").json())

    def list_orders(self, page: int, per_page: int, modified_after: datetime | None = None) -> WooPage[WooOrder]:
        params: dict = {"page": page, "per_page": per_page, "status": "any"}
        if modified_after is not None:
            params.update(modified_after=to_woo_gmt(modified_after), dates_are_gmt="true",
                          orderby="modified", order="asc")
        else:
            params.update(orderby="id", order="asc")
        return self._page(WooOrder, "/orders", params)

    def get_order(self, order_id: int) -> WooOrder:
        return self._parse(WooOrder, self._request("GET", f"/orders/{order_id}").json())

    def create_order_note(self, order_id: int, note: str, customer_note: bool) -> WooOrderNote:
        resp = self._request("POST", f"/orders/{order_id}/notes",
                             json={"note": note, "customer_note": customer_note}, idempotent=False)
        return self._parse(WooOrderNote, resp.json())

    def check_connection(self) -> ConnectionInfo:
        try:
            page = self.list_customers(page=1, per_page=1)
        except WooCommerceError as exc:
            return ConnectionInfo(ok=False, mode=self.mode, message=exc.message, details={"code": exc.code})
        return ConnectionInfo(ok=True, mode=self.mode, message="Connected to WooCommerce REST API v3.",
                              details={"store_url": self.store_url, "customers_total": page.total})
