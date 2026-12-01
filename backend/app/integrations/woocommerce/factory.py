from __future__ import annotations

from app.core.config import DEMO_FIXTURES_DIR, Settings
from app.integrations.woocommerce.demo_gateway import DemoWooGateway
from app.integrations.woocommerce.gateway import WooCommerceGateway
from app.integrations.woocommerce.http_gateway import HttpWooGateway


def build_gateway(settings: Settings) -> WooCommerceGateway:
    if settings.woo_mode == "live":
        return HttpWooGateway(
            settings.woo_store_url,
            settings.woo_consumer_key.get_secret_value(),
            settings.woo_consumer_secret.get_secret_value(),
            timeout=settings.woo_timeout_seconds,
            max_retries=settings.woo_max_retries,
        )
    return DemoWooGateway(DEMO_FIXTURES_DIR)
