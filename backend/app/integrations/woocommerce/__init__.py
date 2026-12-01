"""WooCommerce REST API v3 integration (verified API notes: CRM_DOCUMENT/docs/research/WOOCOMMERCE_API_NOTES.md)."""

from app.integrations.woocommerce.gateway import ConnectionInfo, WooCommerceError, WooCommerceGateway, WooPage

__all__ = ["ConnectionInfo", "WooCommerceError", "WooCommerceGateway", "WooPage"]
