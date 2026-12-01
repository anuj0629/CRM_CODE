from __future__ import annotations

import json

import pytest

from app.domain.webhook_signature import compute_signature
from app.integrations.woocommerce.gateway import WooCommerceError
from app.models import Customer, IntegrationState, Order, SyncError, SyncJob, WebhookEvent
from app.services.sync import SyncService
from tests.conftest import WEBHOOK_SECRET, error_code


def counts(db) -> tuple[int, int, int]:
    return db.query(Customer).count(), db.query(Order).count(), db.query(Order.id).join(
        Customer, Customer.id == Order.customer_id).count()


class TestSync:
    def test_initial_import(self, imported, db):
        stats = imported.stats
        assert stats["customers"]["created"] == 40 and stats["customers"]["failed"] == 0
        assert stats["orders"]["created"] == 100 and stats["orders"]["failed"] == 0
        customers, orders, linked = counts(db)
        assert orders == 100 and linked == 100  # every demo order has a billing e-mail -> linked to a customer
        assert customers > 40  # registered customers + guest checkouts
        stages = {c.lifecycle_stage for c in db.query(Customer)}
        assert {"lead", "new", "loyal", "at_risk", "lapsed"} <= stages

    def test_rerun_is_idempotent(self, imported, db, gateway, settings):
        before = counts(db)
        job = SyncService(db, gateway, settings).run("full")
        assert job.status == "succeeded"
        assert job.stats["customers"]["unchanged"] == 40 and job.stats["orders"]["unchanged"] == 100
        assert counts(db) == before

    def test_guest_order_with_registered_email_links_to_that_customer(self, imported, db):
        guest_orders = db.query(Order).filter(Order.woo_customer_id == 0).all()
        linked_to_registered = [o for o in guest_orders if db.get(Customer, o.customer_id).woo_customer_id]
        assert len(linked_to_registered) == 1
        guests = db.query(Customer).filter_by(source="guest_order").all()
        assert guests and all(g.woo_customer_id is None for g in guests)

    def test_metrics_are_derived_from_counted_orders(self, imported, db):
        for customer in db.query(Customer).filter(Customer.order_count > 0).limit(10):
            orders = db.query(Order).filter(Order.customer_id == customer.id,
                                            Order.status.in_(["processing", "on-hold", "completed"])).all()
            assert customer.order_count == len(orders)
            assert customer.total_spent_cents == sum(o.total_cents for o in orders)

    def test_every_sync_refreshes_stale_lifecycle_stages(self, imported, db, gateway, settings):
        """Stages age with time: a sync must refresh them even when no order changed."""
        lapsed = db.query(Customer).filter_by(lifecycle_stage="lapsed").first()
        lapsed.lifecycle_stage = "active"  # as if it had been computed months ago
        db.commit()
        job = SyncService(db, gateway, settings).run("customers")
        assert job.stats["customers"]["created"] == 0  # nothing new from the store...
        db.refresh(lapsed)
        assert lapsed.lifecycle_stage == "lapsed"  # ...but the stage was recalculated

    def test_incremental_order_sync_uses_cursor(self, imported, db, gateway, settings):
        service = SyncService(db, gateway, settings)
        first = service.run("orders")  # no cursor yet -> full order pass, establishes cursor
        assert first.stats["orders"]["created"] == 0
        assert db.get(IntegrationState, "orders_modified_after:demo") is not None
        new = gateway.simulate_new_order()
        job = service.run("orders")
        assert job.stats["orders"] == {"fetched": 1, "created": 1, "updated": 0, "unchanged": 0, "failed": 0}
        order = db.query(Order).filter_by(woo_order_id=new.id).one()
        assert order.customer_id is not None

    def test_bad_record_is_isolated_and_job_is_partial(self, app, db, gateway, settings, monkeypatch):
        service = SyncService(db, gateway, settings)
        original = service.upsert_order

        def flaky(wo):
            if wo.id == 1005:
                raise ValueError("corrupt order payload")
            return original(wo)

        monkeypatch.setattr(service, "upsert_order", flaky)
        job = service.run("full")
        assert job.status == "partial"
        assert job.stats["orders"]["failed"] == 1 and job.stats["orders"]["created"] == 99
        error = db.query(SyncError).one()
        assert error.woo_id == 1005 and "corrupt" in error.message
        assert db.get(IntegrationState, "orders_modified_after:demo") is None  # cursor not advanced

    def test_api_failure_marks_job_failed(self, db, gateway, settings, monkeypatch):
        def down(*_a, **_k):
            raise WooCommerceError("woocommerce_rest_cannot_view", "Sorry, you cannot list resources.", 401)

        monkeypatch.setattr(gateway, "list_customers", down)
        job = SyncService(db, gateway, settings).run("customers")
        assert job.status == "failed" and "cannot list" in job.error_summary

    def test_concurrent_sync_is_rejected(self, admin, db):
        db.add(SyncJob(kind="full", trigger="manual", mode="demo", status="running", stats={}))
        db.commit()
        resp = admin.post("/api/v1/sync", json={"kind": "full"})
        assert resp.status_code == 409 and error_code(resp) == "sync_in_progress"

    def test_sync_endpoint_admin_only_and_status(self, admin, staff):
        assert staff.post("/api/v1/sync", json={"kind": "full"}).status_code == 403
        job = admin.post("/api/v1/sync", json={"kind": "full"}).json()
        assert job["status"] == "succeeded" and job["mode"] == "demo"
        status = staff.get("/api/v1/integration/status").json()
        assert status["mode"] == "demo" and status["synced_orders"] == 100
        assert status["last_jobs"][0]["id"] == job["id"]
        detail = staff.get(f"/api/v1/sync/jobs/{job['id']}").json()
        assert detail["errors"] == []
        assert staff.post("/api/v1/integration/test-connection").json()["ok"] is True


def signed(body: dict, topic: str, secret: str = WEBHOOK_SECRET) -> tuple[bytes, dict]:
    raw = json.dumps(body).encode()
    return raw, {"X-WC-Webhook-Topic": topic, "X-WC-Webhook-Resource": topic.split(".")[0],
                 "X-WC-Webhook-Signature": compute_signature(secret, raw), "Content-Type": "application/json"}


class TestWebhooks:
    URL = "/api/v1/webhooks/woocommerce"

    def test_valid_order_webhook_is_processed_via_fetch_on_notify(self, anon, db, gateway):
        new = gateway.simulate_new_order()
        # Payload deliberately stale/partial: the CRM must re-fetch the order rather than trust it.
        raw, headers = signed({"id": new.id, "date_modified_gmt": new.date_modified_gmt, "total": "0.01"},
                              "order.created")
        resp = anon.post(self.URL, content=raw, headers=headers)
        assert resp.status_code == 200 and resp.json()["status"] == "accepted"
        db.expire_all()
        order = db.query(Order).filter_by(woo_order_id=new.id).one()
        assert order.total_cents != 1  # real total from the store, not the payload
        assert db.query(WebhookEvent).one().status == "processed"

    def test_invalid_signature_rejected_and_not_stored(self, anon, db):
        raw, headers = signed({"id": 1001}, "order.updated", secret="wrong-secret")
        resp = anon.post(self.URL, content=raw, headers=headers)
        assert resp.status_code == 401 and error_code(resp) == "invalid_signature"
        assert db.query(WebhookEvent).count() == 0

    def test_redelivery_is_deduplicated(self, anon, db):
        raw, headers = signed({"id": 1001, "date_modified_gmt": "2026-11-30T10:00:00"}, "order.updated")
        assert anon.post(self.URL, content=raw, headers=headers).json()["status"] == "accepted"
        assert anon.post(self.URL, content=raw, headers=headers).json()["status"] == "duplicate"
        assert db.query(WebhookEvent).count() == 1

    def test_ping_unsupported_and_garbage(self, anon):
        ping = anon.post(self.URL, content=b"webhook_id=12",
                         headers={"Content-Type": "application/x-www-form-urlencoded"})
        assert ping.status_code == 200 and ping.json()["status"] == "ping"
        raw, headers = signed({"id": 5}, "product.updated")
        assert anon.post(self.URL, content=raw, headers=headers).json()["status"] == "ignored"
        assert anon.post(self.URL, content=b"{}", headers={"Content-Type": "application/json"}).status_code == 401
        raw = b"not json"
        bad = anon.post(self.URL, content=raw, headers={"X-WC-Webhook-Topic": "order.updated",
                                                        "X-WC-Webhook-Signature": compute_signature(WEBHOOK_SECRET,
                                                                                                    raw)})
        assert bad.status_code == 400

    def test_deleted_order_is_marked_trash(self, anon, imported, db):
        raw, headers = signed({"id": 1001}, "order.deleted")
        anon.post(self.URL, content=raw, headers=headers)
        db.expire_all()
        assert db.query(Order).filter_by(woo_order_id=1001).one().status == "trash"

    def test_failed_processing_is_recorded(self, anon, db):
        raw, headers = signed({"id": 999999}, "order.updated")  # unknown in the store -> fetch fails
        anon.post(self.URL, content=raw, headers=headers)
        db.expire_all()
        event = db.query(WebhookEvent).one()
        assert event.status == "failed" and "WooCommerceError" in event.error

    @pytest.mark.parametrize("deliver", [True, False])
    def test_demo_simulator(self, admin, staff, imported, db, deliver):
        assert staff.post("/api/v1/integration/demo/simulate-order").status_code == 403
        result = admin.post("/api/v1/integration/demo/simulate-order",
                            params={"deliver_webhook": deliver}).json()
        db.expire_all()
        exists = db.query(Order).filter_by(woo_order_id=result["woo_order_id"]).count()
        assert exists == (1 if deliver else 0)
