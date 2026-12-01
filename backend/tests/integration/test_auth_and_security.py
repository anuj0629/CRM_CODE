from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.security import SESSION_COOKIE
from app.models import User
from tests.conftest import ADMIN, error_code


def test_login_sets_httponly_cookie_and_returns_user(anon):
    resp = anon.post("/api/v1/auth/login", json={"email": ADMIN[0].upper(), "password": ADMIN[1]})
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"
    cookie = resp.headers["set-cookie"]
    assert SESSION_COOKIE in cookie and "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    assert "password_hash" not in resp.text


def test_wrong_password_returns_consistent_error_shape(anon):
    resp = anon.post("/api/v1/auth/login", json={"email": ADMIN[0], "password": "nope"})
    assert resp.status_code == 401
    body = resp.json()["error"]
    assert body["code"] == "invalid_credentials"
    assert body["request_id"]


def test_unknown_user_gets_same_error(anon):
    resp = anon.post("/api/v1/auth/login", json={"email": "ghost@test.local", "password": "x"})
    assert resp.status_code == 401
    assert error_code(resp) == "invalid_credentials"


def test_protected_endpoints_require_login(anon):
    for path in ("/api/v1/auth/me", "/api/v1/customers", "/api/v1/orders", "/api/v1/dashboard/summary"):
        assert anon.get(path).status_code == 401


def test_tampered_cookie_rejected(app):
    client = TestClient(app, cookies={SESSION_COOKIE: "not-a-jwt"})
    assert client.get("/api/v1/auth/me").status_code == 401


def test_inactive_user_cannot_use_session(admin, db):
    user = db.query(User).filter_by(email=ADMIN[0]).one()
    user.is_active = False
    db.commit()
    assert admin.get("/api/v1/auth/me").status_code == 401


def test_mutation_without_csrf_header_is_rejected(app):
    client = TestClient(app)  # no X-Requested-With header
    resp = client.post("/api/v1/auth/login", json={"email": ADMIN[0], "password": ADMIN[1]})
    assert resp.status_code == 403
    assert error_code(resp) == "csrf_check_failed"


def test_logout_clears_cookie(admin):
    assert admin.post("/api/v1/auth/logout").status_code == 204
    assert admin.get("/api/v1/auth/me").status_code == 401


def test_security_headers_and_request_id(admin):
    resp = admin.get("/api/v1/auth/me")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["x-request-id"]


def test_cors_allows_only_configured_origin(anon):
    ok = anon.options("/api/v1/auth/me", headers={"Origin": "http://localhost:5173",
                                                  "Access-Control-Request-Method": "GET"})
    bad = anon.options("/api/v1/auth/me", headers={"Origin": "https://evil.example",
                                                   "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in bad.headers


def test_health_is_public(anon):
    body = anon.get("/api/v1/health").json()
    assert body["status"] == "ok" and body["woo_mode"] == "demo"
    assert "Rules-based" in body["ai"]


def test_validation_errors_use_standard_shape(admin):
    resp = admin.post("/api/v1/customers", json={"first_name": ""})
    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "validation_error"
    assert isinstance(err["details"], list) and err["details"]
