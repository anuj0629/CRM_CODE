from __future__ import annotations

from datetime import UTC, datetime, timedelta

import respx
from httpx import Response

from app.core.config import DEMO_FIXTURES_DIR
from app.integrations.woocommerce.http_gateway import HttpWooGateway
from app.models import Communication, Customer, Order
from tests.conftest import error_code


def _customer_with_order(db) -> tuple[Customer, Order]:
    order = db.query(Order).filter(Order.customer_id.isnot(None)).order_by(Order.id).first()
    return db.get(Customer, order.customer_id), order


class TestOrders:
    def test_list_filter_search_and_detail(self, staff, imported):
        all_ = staff.get("/api/v1/orders", params={"page_size": 100}).json()
        assert all_["total"] == 100
        dates = [o["date_created_gmt"] for o in all_["items"]]
        assert dates == sorted(dates, reverse=True)

        completed = staff.get("/api/v1/orders", params={"status": "completed", "page_size": 100}).json()["items"]
        assert completed and all(o["status"] == "completed" for o in completed)

        one = all_["items"][0]
        found = staff.get("/api/v1/orders", params={"q": f"#{one['number']}"}).json()["items"]
        assert one["id"] in [o["id"] for o in found]

        detail = staff.get(f"/api/v1/orders/{one['id']}").json()
        assert detail["items"] and detail["item_count"] == sum(i["quantity"] for i in detail["items"])
        assert sum(i["total_cents"] for i in detail["items"]) <= detail["total_cents"] + detail["discount_cents"]

    def test_filter_by_customer_and_amount(self, staff, imported, db):
        customer, _ = _customer_with_order(db)
        mine = staff.get("/api/v1/orders", params={"customer_id": customer.id}).json()["items"]
        assert mine and all(o["customer_id"] == customer.id for o in mine)
        big = staff.get("/api/v1/orders", params={"min_total_cents": 20000, "page_size": 100}).json()["items"]
        assert all(o["total_cents"] >= 20000 for o in big)

    def test_date_range(self, staff, imported):
        since = (datetime.now(UTC) - timedelta(days=30)).isoformat()
        recent = staff.get("/api/v1/orders", params={"date_from": since, "page_size": 100}).json()["items"]
        assert all(o["date_created_gmt"] >= since[:19] for o in recent)

    def test_unknown_order(self, staff):
        assert staff.get("/api/v1/orders/424242").status_code == 404


class TestCommunications:
    def test_log_communication_with_follow_up(self, staff, imported, db):
        customer, order = _customer_with_order(db)
        due = (datetime.now(UTC) + timedelta(days=2)).isoformat()
        resp = staff.post("/api/v1/communications", json={
            "customer_id": customer.id, "order_id": order.id, "channel": "phone", "direction": "inbound",
            "subject": "Delivery question", "body": "Asked when the order ships.",
            "follow_up": {"title": "Confirm dispatch date", "due_at": due}})
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["status"] == "logged" and body["order_number"] == order.number
        fus = staff.get("/api/v1/follow-ups", params={"customer_id": customer.id}).json()["items"]
        assert [f["title"] for f in fus] == ["Confirm dispatch date"]
        types = [a["type"] for a in staff.get(f"/api/v1/customers/{customer.id}/activities").json()["items"][:3]]
        assert "communication_logged" in types and "follow_up_created" in types

    def test_cannot_record_as_sent(self, staff, imported, db):
        customer, _ = _customer_with_order(db)
        resp = staff.post("/api/v1/communications", json={"customer_id": customer.id, "channel": "email",
                                                          "direction": "outbound", "body": "Hi", "status": "sent"})
        assert resp.status_code == 422

    def test_order_must_belong_to_customer(self, staff, imported, db):
        customer, _ = _customer_with_order(db)
        other = db.query(Order).filter(Order.customer_id != customer.id).first()
        resp = staff.post("/api/v1/communications", json={"customer_id": customer.id, "order_id": other.id,
                                                          "channel": "email", "direction": "outbound", "body": "x"})
        assert resp.status_code == 400

    def _draft(self, staff, db, with_order=True) -> int:
        customer, order = _customer_with_order(db)
        payload = {"customer_id": customer.id, "channel": "email", "direction": "outbound",
                   "subject": "Your order", "body": "It ships tomorrow.", "status": "draft"}
        if with_order:
            payload["order_id"] = order.id
        comm_id = staff.post("/api/v1/communications", json=payload).json()["id"]
        db.rollback()  # end the test session's read snapshot so it sees the API's commit
        return comm_id

    def test_post_to_woocommerce_requires_confirmation_and_order(self, staff, imported, db):
        cid = self._draft(staff, db)
        resp = staff.post(f"/api/v1/communications/{cid}/post-to-woocommerce", json={"confirm": False})
        assert resp.status_code == 400 and error_code(resp) == "confirmation_required"
        no_order = self._draft(staff, db, with_order=False)
        resp = staff.post(f"/api/v1/communications/{no_order}/post-to-woocommerce", json={"confirm": True})
        assert error_code(resp) == "order_required"

    def test_demo_post_is_labelled_simulated_and_locks_record(self, staff, imported, db):
        cid = self._draft(staff, db)
        resp = staff.post(f"/api/v1/communications/{cid}/post-to-woocommerce",
                          json={"confirm": True, "customer_note": True})
        assert resp.status_code == 200
        assert resp.json()["status"] == "simulated" and resp.json()["woo_note_id"]
        again = staff.post(f"/api/v1/communications/{cid}/post-to-woocommerce", json={"confirm": True})
        assert again.status_code == 409
        assert staff.patch(f"/api/v1/communications/{cid}", json={"body": "edit"}).status_code == 409

    def test_live_post_success_and_failure(self, app, staff, imported, db):
        live = HttpWooGateway("https://shop.example.com", "ck_test", "cs_test", sleep=lambda _s: None)
        app.state.woo_gateway = live
        cid = self._draft(staff, db)
        order = db.get(Order, db.get(Communication, cid).order_id)
        url = f"https://shop.example.com/wp-json/wc/v3/orders/{order.woo_order_id}/notes"
        with respx.mock(assert_all_called=True) as mock:
            note = {"id": 77, "note": "x", "customer_note": False}
            route = mock.post(url).mock(return_value=Response(201, json=note))
            resp = staff.post(f"/api/v1/communications/{cid}/post-to-woocommerce", json={"confirm": True})
            assert resp.json()["status"] == "posted_to_woocommerce" and resp.json()["woo_note_id"] == 77
            assert route.calls.last.request.headers["authorization"].startswith("Basic ")

        failing = self._draft(staff, db)
        order2 = db.get(Order, db.get(Communication, failing).order_id)
        with respx.mock() as mock:
            mock.post(f"https://shop.example.com/wp-json/wc/v3/orders/{order2.woo_order_id}/notes").mock(
                return_value=Response(500, json={"code": "internal", "message": "boom"}))
            resp = staff.post(f"/api/v1/communications/{failing}/post-to-woocommerce", json={"confirm": True})
            assert resp.status_code == 502
            assert len(mock.calls) == 1  # POST is never blindly retried
        db.rollback()
        assert db.get(Communication, failing).status == "failed"
        assert DEMO_FIXTURES_DIR.exists()

    def test_list_filters(self, staff, imported, db):
        customer, _ = _customer_with_order(db)
        for channel in ("email", "phone", "internal_note"):
            staff.post("/api/v1/communications", json={"customer_id": customer.id, "channel": channel,
                                                       "direction": "internal", "body": f"{channel} note"})
        phone = staff.get("/api/v1/communications", params={"channel": "phone"}).json()["items"]
        assert [c["channel"] for c in phone] == ["phone"]
        searched = staff.get("/api/v1/communications", params={"q": "internal_note note"}).json()["items"]
        assert len(searched) == 1


class TestFollowUps:
    def test_lifecycle_overdue_and_complete(self, staff, imported, db):
        customer, _ = _customer_with_order(db)
        past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
        future = (datetime.now(UTC) + timedelta(days=5)).isoformat()
        overdue = staff.post("/api/v1/follow-ups", json={"customer_id": customer.id, "title": "Late call",
                                                         "due_at": past}).json()
        staff.post("/api/v1/follow-ups", json={"customer_id": customer.id, "title": "Next week", "due_at": future})
        assert overdue["is_overdue"] is True
        listed = staff.get("/api/v1/follow-ups", params={"due": "overdue"}).json()["items"]
        assert [f["title"] for f in listed] == ["Late call"]
        assert staff.get("/api/v1/follow-ups", params={"due": "upcoming"}).json()["total"] == 1
        done = staff.patch(f"/api/v1/follow-ups/{overdue['id']}", json={"status": "done"}).json()
        assert done["status"] == "done" and done["completed_at"] and not done["is_overdue"]
        mine = staff.get("/api/v1/follow-ups", params={"mine": True, "status": "all"}).json()
        assert mine["total"] == 2

    def test_validation(self, staff, imported, db):
        customer, _ = _customer_with_order(db)
        resp = staff.post("/api/v1/follow-ups", json={"customer_id": customer.id, "title": "x",
                                                      "due_at": datetime.now(UTC).isoformat()})
        assert resp.status_code == 422
        assert staff.post("/api/v1/follow-ups", json={"customer_id": 99999, "title": "Valid",
                                                      "due_at": datetime.now(UTC).isoformat()}).status_code == 404


class TestDashboard:
    def test_summary_matches_database(self, staff, imported, db):
        s = staff.get("/api/v1/dashboard/summary").json()
        assert s["data_mode"] == "demo"
        assert s["orders_total"] == db.query(Order).count() == 100
        assert s["customers_total"] == db.query(Customer).filter(Customer.merged_into_id.is_(None)).count()
        assert len(s["revenue_by_day"]) == 30
        assert sum(d["revenue_cents"] for d in s["revenue_by_day"]) == s["revenue_30d_cents"]
        assert sum(s["orders_by_status"].values()) == 100
        assert sum(s["customers_by_stage"].values()) == s["customers_total"]
        assert len(s["customers_by_stage"]) >= 5  # every lifecycle segment represented in demo data
        assert s["recent_orders"] and s["sync"]["last_job"]["status"] == "succeeded"

    def test_empty_dashboard(self, staff):
        s = staff.get("/api/v1/dashboard/summary").json()
        assert s["customers_total"] == 0 and s["orders_total"] == 0 and s["sync"]["last_job"] is None
