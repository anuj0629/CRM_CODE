"""WooCommerce webhook signatures.

Official docs: X-WC-Webhook-Signature is "a base64 encoded HMAC-SHA256 hash of the payload", keyed with
the webhook secret. It must be computed over the *raw* request body bytes.
"""

from __future__ import annotations

import base64
import hashlib
import hmac


def compute_signature(secret: str, body: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).digest()
    return base64.b64encode(digest).decode("ascii")


def verify_signature(secret: str, body: bytes, signature_header: str | None) -> bool:
    """Constant-time comparison. Fails closed when the secret or header is missing."""
    if not secret or not signature_header:
        return False
    expected = compute_signature(secret, body)
    return hmac.compare_digest(expected.encode("ascii"), signature_header.strip().encode("ascii", "ignore"))
