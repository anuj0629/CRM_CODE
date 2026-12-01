"""FastAPI application factory.

    uvicorn app.main:create_app --factory --reload   (development; see scripts/start-backend.ps1)
    create_app(settings, gateway=..., ai_provider=...)  (tests inject fakes)
"""

from __future__ import annotations

import logging
import mimetypes
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Engine, text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.ai.base import AIProvider
from app.ai.factory import build_ai_provider, provider_label
from app.api.v1.router import api_router
from app.core.config import FRONTEND_DIST_DIR, Settings, get_settings
from app.core.database import make_engine, make_session_factory
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, log_event, request_id_var
from app.integrations.woocommerce.factory import build_gateway
from app.integrations.woocommerce.gateway import ConnectionInfo, WooCommerceError, WooCommerceGateway

logger = logging.getLogger("app")
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "StoreLinkCRM"
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}


class MisconfiguredGateway:
    """Stands in when live mode is misconfigured: the app still starts, and every WooCommerce call reports
    the configuration problem clearly instead of crashing."""

    mode = "live"

    def __init__(self, reason: str):
        self.reason = reason

    def _fail(self, *_a, **_k):
        raise WooCommerceError("not_configured", self.reason)

    list_customers = get_customer = list_orders = get_order = create_order_note = _fail

    def check_connection(self) -> ConnectionInfo:
        return ConnectionInfo(ok=False, mode="live", message=self.reason, details={"code": "not_configured"})


def create_app(settings: Settings | None = None, *, gateway: WooCommerceGateway | None = None,
               ai_provider: AIProvider | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="StoreLink CRM API", version=__version__, docs_url="/api/docs",
                  openapi_url="/api/openapi.json", redoc_url=None,
                  description="CRM for WooCommerce stores. All endpoints are under /api/v1.")
    app.state.settings = settings
    app.state.engine = engine or make_engine(settings.database_url)
    app.state.session_factory = make_session_factory(app.state.engine)
    app.state.gateway_error = None
    if gateway is None:
        try:
            gateway = build_gateway(settings)
        except ValueError as exc:
            app.state.gateway_error = str(exc)
            gateway = MisconfiguredGateway(str(exc))
            logger.error("WooCommerce live mode misconfigured: %s", exc)
    app.state.woo_gateway = gateway
    app.state.ai_provider = ai_provider or build_ai_provider(settings)
    if not settings.secret_key.get_secret_value():
        logger.warning("SECRET_KEY is not set: using a temporary key (sessions reset on restart).")

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        started = time.perf_counter()
        try:
            path = request.url.path
            if (request.method in MUTATING and path.startswith("/api/") and not path.startswith("/api/v1/webhooks/")
                    and request.headers.get(CSRF_HEADER) != CSRF_VALUE):
                return JSONResponse(status_code=403, content={"error": {
                    "code": "csrf_check_failed", "message": "Missing X-Requested-With header.",
                    "details": None, "request_id": rid}})
            response = await call_next(request)
            response.headers["X-Request-ID"] = rid
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "same-origin"
            if path.startswith("/api/"):
                log_event(logger, "request", method=request.method, path=path, status=response.status_code,
                          ms=round((time.perf_counter() - started) * 1000, 1))
            return response
        finally:
            request_id_var.reset(token)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Requested-With"],
    )
    register_exception_handlers(app)
    app.include_router(api_router, prefix="/api/v1")

    @app.get("/api/v1/health", tags=["health"])
    def health() -> dict:
        db_ok = True
        try:
            with app.state.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:  # pragma: no cover - reported, not raised
            db_ok = False
        return {"status": "ok" if db_ok else "degraded", "version": __version__, "database": db_ok,
                "woo_mode": app.state.woo_gateway.mode, "gateway_error": app.state.gateway_error,
                "ai": provider_label(app.state.ai_provider)}

    if settings.serve_frontend and FRONTEND_DIST_DIR.exists():
        mount_frontend(app, FRONTEND_DIST_DIR)
    return app


# Python's mimetypes reads the Windows registry, which on some PCs maps .js to text/plain. With the
# X-Content-Type-Options: nosniff header, browsers then refuse to run the app's scripts (blank page).
_WEB_MIME_TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
                   ".woff2": "font/woff2", ".json": "application/json", ".html": "text/html"}


def mount_frontend(app: FastAPI, dist_dir: Path) -> None:
    """Production-style single-port run: serve the built React app and fall back to index.html."""
    for ext, mime in _WEB_MIME_TYPES.items():
        mimetypes.add_type(mime, ext)
    assets = dist_dir / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")
    index = dist_dir / "index.html"
    root = dist_dir.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise StarletteHTTPException(status_code=404, detail="Not found")
        candidate = (dist_dir / full_path).resolve()
        if full_path and candidate.is_file() and root in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)
