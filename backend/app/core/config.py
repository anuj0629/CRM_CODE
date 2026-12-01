"""Application settings, loaded from environment variables and the project-root .env file.

Secrets are wrapped in SecretStr, so they never appear in repr() output, logs or API responses.
"""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> parents[3] is the project root (works after copying to another PC).
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = PROJECT_ROOT / "database" / "crm.db"
DEMO_FIXTURES_DIR = PROJECT_ROOT / "database" / "seed" / "woocommerce_demo"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"
DEMO_WEBHOOK_SECRET = "demo-webhook-secret"  # noqa: S105 - used only for the synthetic demo store


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    database_url: str = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"

    # --- Auth ---
    secret_key: SecretStr = SecretStr("")
    access_token_minutes: int = 480
    cookie_secure: bool = False
    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    serve_frontend: bool = False

    # --- Seed users (created by `python -m app.seed`) ---
    seed_admin_email: str = "admin@storelink.local"
    seed_admin_password: SecretStr = SecretStr("")
    seed_staff_email: str = "staff@storelink.local"
    seed_staff_password: SecretStr = SecretStr("")

    # --- WooCommerce ---
    woo_mode: Literal["demo", "live"] = "demo"
    woo_store_url: str = ""
    woo_consumer_key: SecretStr = SecretStr("")
    woo_consumer_secret: SecretStr = SecretStr("")
    woo_webhook_secret: SecretStr = SecretStr("")
    woo_timeout_seconds: float = 15.0
    woo_max_retries: int = 3
    woo_per_page: int = 100

    # --- AI (Claude); without a key, the labelled rules-based provider is used ---
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: str = "claude-opus-5-5"
    ai_server_side_fallbacks: bool = True
    agent_max_turns: int = 25
    agent_max_proposals: int = 10

    # --- Customer lifecycle thresholds (days / orders) ---
    lifecycle_new_days: int = 30
    lifecycle_active_days: int = 90
    lifecycle_at_risk_days: int = 180
    lifecycle_loyal_min_orders: int = 3

    @field_validator("woo_store_url")
    @classmethod
    def _strip_url(cls, v: str) -> str:
        return v.strip().rstrip("/")

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.frontend_origins.split(",") if o.strip()]

    @property
    def effective_secret_key(self) -> str:
        return self.secret_key.get_secret_value() or _ephemeral_secret()

    @property
    def effective_webhook_secret(self) -> str:
        configured = self.woo_webhook_secret.get_secret_value()
        if configured:
            return configured
        return DEMO_WEBHOOK_SECRET if self.woo_mode == "demo" else ""

    @property
    def ai_live(self) -> bool:
        return bool(self.anthropic_api_key.get_secret_value())


@lru_cache
def _ephemeral_secret() -> str:
    """Per-process random key used when SECRET_KEY is unset (sessions reset on restart)."""
    return secrets.token_urlsafe(48)


@lru_cache
def get_settings() -> Settings:
    return Settings()
