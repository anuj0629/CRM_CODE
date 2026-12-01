from __future__ import annotations

import pytest

from app.models import AuditEvent, Customer
from tests.conftest import error_code

NEW = {"first_name": "Maria", "last_name": "Lopez", "email": "maria.lopez@example.com", "phone": "+34 600 555 010",
       "city": "Madrid", "country": "es"}


def create(client, **overrides):
    return client.post("/api/v1/customers", json={**NEW, **overrides})


class TestCreate:
    def test_create_customer(self, staff, db):
        resp = create(staff)
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["full_name"] == "Maria Lopez"
        assert body["country"] == "ES"
        assert body["source"] == "manual" and body["lifecycle_stage"] == "lead"
        assert body["woo_owned_fields"] == []
        assert db.query(AuditEvent).filter_by(action="customer.created").count() == 1

    def test_duplicate_email_is_rejected_with_link_to_existing(self, staff):
        first = create(staff).json()
        resp = create(staff, email="  MARIA.LOPEZ@example.com ")
        assert resp.status_code == 409
        assert error_code(resp) == "duplicate_email"
        assert resp.json()["error"]["details"]["existing_customer_id"] == first["id"]

    def test_possible_duplicates_are_reported(self, staff):
        create(staff)
        resp = create(staff, first_name="Mari", email="m.lopez@example.org")  # same phone, similar name
        assert resp.status_code == 201
        hints = resp.json()["possible_duplicates"]
        assert hints and hints[0]["score"] >= 50
        assert "Same phone number" in hints[0]["reasons"]

    @pytest.mark.parametrize(("payload", "field"), [
        ({"first_name": "No", "last_name": "Contact", "email": None, "phone": None}, ""),
        ({**NEW, "email": "bad-email"}, "email"),
        ({**NEW, "country": "Spain"}, "country"),
        ({**NEW, "first_name": "x" * 101}, "first_name"),
    ])
    def test_validation(self, staff, payload, field):
        resp = staff.post("/api/v1/customers", json=payload)
        assert resp.status_code == 422
        assert any(field in d["field"] for d in resp.json()["error"]["details"])


class TestReadUpdate:
    def test_get_and_404(self, staff):
        cid = create(staff).json()["id"]
        assert staff.get(f"/api/v1/customers/{cid}").json()["email"] == NEW["email"]
        assert staff.get("/api/v1/customers/99999").status_code == 404

    def test_update_manual_customer_records_activity(self, staff):
        cid = create(staff).json()["id"]
        resp = staff.patch(f"/api/v1/customers/{cid}", json={"company": "Lopez Outdoor", "notes": "Prefers e-mail"})
        assert resp.status_code == 200
        assert resp.json()["company"] == "Lopez Outdoor"
        timeline = staff.get(f"/api/v1/customers/{cid}/activities").json()["items"]
        assert timeline[0]["type"] == "customer_updated"

    def test_woocommerce_owned_fields_are_locked(self, staff, imported, db):
        linked = db.query(Customer).filter(Customer.woo_customer_id.isnot(None)).first()
        resp = staff.patch(f"/api/v1/customers/{linked.id}", json={"email": "changed@example.com"})
        assert resp.status_code == 409
        assert error_code(resp) == "woocommerce_owned_field"
        ok = staff.patch(f"/api/v1/customers/{linked.id}", json={"notes": "CRM-only note"})
        assert ok.status_code == 200 and ok.json()["notes"] == "CRM-only note"
        assert "email" in ok.json()["woo_owned_fields"]

    def test_update_cannot_steal_another_email(self, staff):
        create(staff)
        other = create(staff, email="other@example.com", phone=None).json()
        resp = staff.patch(f"/api/v1/customers/{other['id']}", json={"email": NEW["email"]})
        assert resp.status_code == 409


class TestListing:
    def test_search_filter_sort_paginate(self, staff, imported):
        all_ = staff.get("/api/v1/customers", params={"page_size": 100}).json()
        assert all_["total"] >= 40
        by_name = staff.get("/api/v1/customers", params={"q": "harper"}).json()["items"]
        assert {c["last_name"] for c in by_name} == {"Harper"}
        loyal = staff.get("/api/v1/customers", params={"stage": "loyal", "page_size": 100}).json()["items"]
        assert loyal and all(c["lifecycle_stage"] == "loyal" for c in loyal)
        guests = staff.get("/api/v1/customers", params={"source": "guest_order", "page_size": 100}).json()["items"]
        assert guests and all(c["woo_customer_id"] is None for c in guests)
        top = staff.get("/api/v1/customers", params={"sort": "total_spent", "order": "desc", "page_size": 5}).json()
        spent = [c["total_spent_cents"] for c in top["items"]]
        assert spent == sorted(spent, reverse=True) and len(spent) == 5
        page2 = staff.get("/api/v1/customers", params={"page": 2, "page_size": 10}).json()
        assert page2["page"] == 2 and len(page2["items"]) == 10

    def test_tag_filter_and_tag_management(self, staff):
        cid = create(staff).json()["id"]
        tags = staff.get("/api/v1/tags").json()
        vip = next(t for t in tags if t["name"] == "VIP")
        assert staff.post(f"/api/v1/customers/{cid}/tags/{vip['id']}").json()["tags"][0]["name"] == "VIP"
        listed = staff.get("/api/v1/customers", params={"tag_id": vip["id"]}).json()["items"]
        assert [c["id"] for c in listed] == [cid]
        assert staff.delete(f"/api/v1/customers/{cid}/tags/{vip['id']}").json()["tags"] == []

    def test_create_tag_rejects_duplicates(self, staff):
        assert staff.post("/api/v1/tags", json={"name": "Trade", "color": "teal"}).status_code == 201
        assert staff.post("/api/v1/tags", json={"name": "trade"}).status_code == 409


class TestDuplicatesAndMerge:
    def test_planted_duplicates_are_detected(self, staff, imported):
        pairs = staff.get("/api/v1/customers/duplicates").json()
        names = [{p["a"]["first_name"], p["b"]["first_name"]} for p in pairs]
        assert {"Priya"} in names          # same mailbox with +tag
        assert {"Jonathan", "Jon"} in names  # same phone, shortened name

    def test_merge_is_admin_only(self, staff):
        a = create(staff).json()["id"]
        b = create(staff, email="dup@example.com").json()["id"]
        resp = staff.post(f"/api/v1/customers/{a}/merge", json={"duplicate_id": b})
        assert resp.status_code == 403

    def test_merge_moves_history_and_hides_duplicate(self, admin, staff):
        a = create(staff).json()["id"]
        b = create(staff, email="maria.l@example.org", company="Lopez Co").json()["id"]
        staff.post("/api/v1/communications", json={"customer_id": b, "channel": "phone", "direction": "inbound",
                                                   "body": "Called about sizing"})
        resp = admin.post(f"/api/v1/customers/{a}/merge", json={"duplicate_id": b})
        assert resp.status_code == 200, resp.text
        assert resp.json()["company"] == "Lopez Co"  # gap filled from duplicate
        assert admin.get(f"/api/v1/customers/{b}").status_code == 404
        comms = admin.get("/api/v1/communications", params={"customer_id": a}).json()
        assert comms["total"] == 1
        timeline = admin.get(f"/api/v1/customers/{a}/activities").json()["items"]
        assert timeline[0]["type"] == "customer_merged"

    def test_woocommerce_record_must_be_primary(self, admin, imported, db):
        linked = db.query(Customer).filter(Customer.woo_customer_id.isnot(None)).first()
        manual = create(admin, email="x@example.com", phone=None).json()["id"]
        resp = admin.post(f"/api/v1/customers/{manual}/merge", json={"duplicate_id": linked.id})
        assert resp.status_code == 409
        assert error_code(resp) == "woocommerce_record_must_be_primary"
        assert admin.post(f"/api/v1/customers/{manual}/merge", json={"duplicate_id": manual}).status_code == 400
