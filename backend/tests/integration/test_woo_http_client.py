"""Live WooCommerce REST v3 client, tested against mocked HTTP (respx). Shapes follow the official docs."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
import respx
from httpx import Response

from app.integrations.woocommerce.gateway import WooCommerceError
from app.integrations.woocommerce.http_gateway import HttpWooGateway

BASE = "https://shop.example.com/wp-json/wc/v3"
CUSTOMER = {"id": 25, "email": "a@example.com", "first_name": "A", "last_name": "B",
            "billing": {"first_name": "A", "phone": "555", "city": None, "country": "US"},
            "date_created_gmt": "2026-01-01T10:00:00", "unknown_future_field": {"x": 1}}
ORDER = {"id": 727, "number": 727, "status": "processing", "currency": "USD", "total": "29.35", "customer_id": 0,
         "billing": {"email": "guest@example.com"}, "line_items": [{"id": 1, "name": "Socks", "quantity": 2,
                                                                     "total": "20.00"}]}


@pytest.fixture
def sleeps() -> list[float]:
    return []


@pytest.fixture
def gw(sleeps) -> HttpWooGateway:
    return HttpWooGateway("https://shop.example.com/", "ck_key", "cs_secret", max_retries=3, sleep=sleeps.append)


def test_requires_https_and_credentials():
    with pytest.raises(ValueError, match="https"):
        HttpWooGateway("http://shop.example.com", "ck", "cs")
    with pytest.raises(ValueError, match="CONSUMER"):
        HttpWooGateway("https://shop.example.com", "", "")


@respx.mock
def test_list_customers_basic_auth_pagination_and_tolerant_parsing(gw):
    route = respx.get(f"{BASE}/customers").mock(return_value=Response(
        200, json=[CUSTOMER], headers={"X-WP-Total": "201", "X-WP-TotalPages": "3"}))
    page = gw.list_customers(page=2, per_page=100)
    assert page.total == 201 and page.total_pages == 3
    assert page.items[0].id == 25 and page.items[0].billing.city == ""
    req = route.calls.last.request
    assert req.headers["authorization"] == httpx.BasicAuth("ck_key", "cs_secret")._auth_header
    assert req.url.params["page"] == "2" and req.url.params["per_page"] == "100"


@respx.mock
def test_incremental_orders_query_params(gw):
    route = respx.get(f"{BASE}/orders").mock(return_value=Response(200, json=[ORDER]))
    page = gw.list_orders(1, 100, modified_after=datetime(2026, 11, 30, 8, 0, tzinfo=UTC))
    params = route.calls.last.request.url.params
    assert params["modified_after"] == "2026-11-30T08:00:00"
    assert params["dates_are_gmt"] == "true" and params["orderby"] == "modified" and params["status"] == "any"
    assert page.items[0].number == "727" and page.total == 1


@respx.mock
def test_retries_5xx_then_succeeds(gw, sleeps):
    respx.get(f"{BASE}/orders/727").mock(side_effect=[Response(503), Response(502), Response(200, json=ORDER)])
    assert gw.get_order(727).id == 727
    assert sleeps == [0.5, 1.0]  # exponential backoff


@respx.mock
def test_respects_retry_after_on_429(gw, sleeps):
    respx.get(f"{BASE}/customers/25").mock(side_effect=[Response(429, headers={"Retry-After": "2"}),
                                                       Response(200, json=CUSTOMER)])
    gw.get_customer(25)
    assert sleeps == [2.0]


@respx.mock
def test_gives_up_after_max_retries(gw):
    respx.get(f"{BASE}/orders/727").mock(return_value=Response(500, json={"code": "x", "message": "Down"}))
    with pytest.raises(WooCommerceError) as err:
        gw.get_order(727)
    assert err.value.status == 500 and err.value.message == "Down"


@respx.mock
def test_maps_woocommerce_error_body(gw):
    respx.get(f"{BASE}/customers/1").mock(return_value=Response(
        401, json={"code": "woocommerce_rest_cannot_view", "message": "Sorry, you cannot view this resource.",
                   "data": {"status": 401}}))
    with pytest.raises(WooCommerceError) as err:
        gw.get_customer(1)
    assert err.value.code == "woocommerce_rest_cannot_view" and err.value.status == 401


@respx.mock
def test_network_errors_and_timeouts(gw, sleeps):
    respx.get(f"{BASE}/orders/1").mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(WooCommerceError) as err:
        gw.get_order(1)
    assert err.value.code == "network_error" and len(sleeps) == 2
    respx.get(f"{BASE}/orders/2").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(WooCommerceError, match="timeout"):
        gw.get_order(2)


@respx.mock
def test_invalid_payloads(gw):
    respx.get(f"{BASE}/orders/3").mock(return_value=Response(200, json={"status": "processing"}))  # no id
    with pytest.raises(WooCommerceError, match="invalid_response"):
        gw.get_order(3)
    respx.get(f"{BASE}/orders").mock(return_value=Response(200, text="<html>maintenance</html>"))
    with pytest.raises(WooCommerceError, match="invalid_response"):
        gw.list_orders(1, 10)


@respx.mock
def test_create_order_note_is_not_retried(gw):
    route = respx.post(f"{BASE}/orders/727/notes").mock(return_value=Response(503))
    with pytest.raises(WooCommerceError):
        gw.create_order_note(727, "Hello", customer_note=True)
    assert route.call_count == 1
    sent = route.calls.last.request
    assert b'"customer_note":true' in sent.content.replace(b" ", b"")


@respx.mock
def test_check_connection(gw):
    respx.get(f"{BASE}/customers").mock(side_effect=[
        Response(200, json=[CUSTOMER], headers={"X-WP-Total": "42", "X-WP-TotalPages": "42"}),
        Response(401, json={"code": "woocommerce_rest_authentication_error", "message": "Invalid signature"})])
    ok = gw.check_connection()
    assert ok.ok and ok.details["customers_total"] == 42
    bad = gw.check_connection()
    assert not bad.ok and bad.details["code"] == "woocommerce_rest_authentication_error"
