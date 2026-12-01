"""Shared fixtures. Every test gets its own SQLite file, a fresh demo store and the rules-based AI provider,
so tests are isolated, offline and deterministic."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.rules_provider import RulesProvider
from app.core.config import DEMO_FIXTURES_DIR, PROJECT_ROOT, Settings
from app.core.database import Base, make_engine
from app.integrations.woocommerce.demo_gateway import DemoWooGateway
from app.main import create_app
from app.models import Tag
from app.services.sync import SyncService
from app.services.users import ensure_user

ADMIN = ("admin@test.local", "Admin-Pass-123")
STAFF = ("staff@test.local", "Staff-Pass-123")
CSRF = {"X-Requested-With": "StoreLinkCRM"}
WEBHOOK_SECRET = "whsec-test-secret"


def pytest_configure(config: pytest.Config) -> None:
    # Keep pytest's temp files inside the project folder (project rule: nothing written outside it).
    if not config.option.basetemp:
        config.option.basetemp = str(PROJECT_ROOT / ".tmp" / "pytest")


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        log_level="WARNING",
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        secret_key="unit-test-secret-key-not-for-production-use",
        woo_mode="demo",
        woo_webhook_secret=WEBHOOK_SECRET,
        anthropic_api_key="",
        frontend_origins="http://localhost:5173",
    )


@pytest.fixture
def gateway() -> DemoWooGateway:
    return DemoWooGateway(DEMO_FIXTURES_DIR)


@pytest.fixture
def app(settings, gateway):
    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)
    application = create_app(settings, gateway=gateway, ai_provider=RulesProvider(), engine=engine)
    with application.state.session_factory() as s:
        ensure_user(s, ADMIN[0], "Ada Admin", ADMIN[1], "admin")
        ensure_user(s, STAFF[0], "Sam Staff", STAFF[1], "staff")
        for name, color in (("VIP", "amber"), ("Needs attention", "rose"), ("Win-back", "violet")):
            s.add(Tag(name=name, color=color))
        s.commit()
    yield application
    engine.dispose()


@pytest.fixture
def db(app) -> Iterator[Session]:
    session = app.state.session_factory()
    yield session
    session.close()


def _client(app, creds: tuple[str, str] | None) -> TestClient:
    client = TestClient(app, headers=CSRF)
    if creds:
        resp = client.post("/api/v1/auth/login", json={"email": creds[0], "password": creds[1]})
        assert resp.status_code == 200, resp.text
    return client


@pytest.fixture
def anon(app) -> TestClient:
    return _client(app, None)


@pytest.fixture
def admin(app) -> TestClient:
    return _client(app, ADMIN)


@pytest.fixture
def staff(app) -> TestClient:
    return _client(app, STAFF)


@pytest.fixture
def imported(app, db, gateway, settings):
    """Database after a full initial import from the demo store."""
    job = SyncService(db, gateway, settings).run("full", "initial")
    assert job.status == "succeeded", job.error_summary
    return job


def error_code(resp) -> str:
    return resp.json()["error"]["code"]
