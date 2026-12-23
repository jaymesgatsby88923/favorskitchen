"""Signature + verify-token helpers."""

import hashlib
import hmac

from app.utils.security import compute_signature, verify_signature, verify_token_matches

SECRET = "app-secret"
BODY = b'{"object":"whatsapp_business_account","entry":[]}'


def test_compute_signature_matches_meta_format():
    expected = "sha256=" + hmac.new(SECRET.encode(), BODY, hashlib.sha256).hexdigest()
    assert compute_signature(SECRET, BODY) == expected


def test_valid_signature_accepted():
    assert verify_signature(SECRET, BODY, compute_signature(SECRET, BODY))


def test_uppercase_hex_signature_accepted():
    sig = compute_signature(SECRET, BODY)
    assert verify_signature(SECRET, BODY, "sha256=" + sig.removeprefix("sha256=").upper())


def test_tampered_body_rejected():
    sig = compute_signature(SECRET, BODY)
    assert not verify_signature(SECRET, BODY + b" ", sig)


def test_wrong_secret_rejected():
    assert not verify_signature(SECRET, BODY, compute_signature("other-secret", BODY))


def test_missing_signature_rejected():
    assert not verify_signature(SECRET, BODY, None)
    assert not verify_signature(SECRET, BODY, "")


def test_signature_without_prefix_rejected():
    digest = compute_signature(SECRET, BODY).removeprefix("sha256=")
    assert not verify_signature(SECRET, BODY, digest)


def test_sha1_style_header_rejected():
    assert not verify_signature(SECRET, BODY, "sha1=abc123")


def test_empty_app_secret_never_validates():
    assert not verify_signature("", BODY, compute_signature("", BODY))


def test_verify_token_matches():
    assert verify_token_matches("token", "token")
    assert not verify_token_matches("token", "other")
    assert not verify_token_matches("token", None)
    assert not verify_token_matches("", "")
