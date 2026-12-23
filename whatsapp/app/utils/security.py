"""Webhook security helpers.

Meta signs every webhook POST with HMAC-SHA256 using the App Secret and sends
the result in the `X-Hub-Signature-256` header as `sha256=<hex digest>`.
The signature must be computed over the *raw* request body bytes.
"""

import hashlib
import hmac

SIGNATURE_PREFIX = "sha256="


def compute_signature(app_secret: str, body: bytes) -> str:
    digest = hmac.new(app_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"{SIGNATURE_PREFIX}{digest}"


def verify_signature(app_secret: str, body: bytes, signature_header: str | None) -> bool:
    """Constant-time check of the X-Hub-Signature-256 header."""
    if not app_secret or not signature_header:
        return False
    signature_header = signature_header.strip()
    if not signature_header.startswith(SIGNATURE_PREFIX):
        return False
    expected = compute_signature(app_secret, body)
    return hmac.compare_digest(expected.encode("utf-8"), signature_header.lower().encode("utf-8"))


def verify_token_matches(expected: str, supplied: str | None) -> bool:
    """Constant-time comparison for the webhook verify token."""
    if not expected or supplied is None:
        return False
    return hmac.compare_digest(expected.encode("utf-8"), supplied.encode("utf-8"))
