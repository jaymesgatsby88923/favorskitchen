"""Logs must never contain secrets."""

import json
import logging

from app.utils.logging import REDACTED, JsonFormatter, Redactor, mask_phone

SECRET = "EAAG-super-secret-token"


def format_record(message: str, *args, exc_info=None, **extra) -> dict:
    formatter = JsonFormatter(Redactor([SECRET]))
    record = logging.LogRecord("test", logging.ERROR, __file__, 1, message, args, exc_info)
    for key, value in extra.items():
        setattr(record, key, value)
    return json.loads(formatter.format(record))


def test_known_secret_is_redacted_from_message_and_extras():
    entry = format_record("token is %s", SECRET, detail=f"Bearer {SECRET}")
    assert SECRET not in json.dumps(entry)
    assert entry["message"] == f"token is {REDACTED}"


def test_verify_token_in_access_log_is_redacted():
    line = 'GET /webhook/whatsapp?hub.mode=subscribe&hub.verify_token=abc123xyz&hub.challenge=42 HTTP/1.1'
    entry = format_record(line)
    assert "abc123xyz" not in entry["message"]
    assert "hub.challenge=42" in entry["message"]


def test_bearer_tokens_are_redacted_even_if_unknown():
    entry = format_record("Authorization: Bearer some.unknown-token_value")
    assert "some.unknown-token_value" not in entry["message"]


def test_secret_in_exception_traceback_is_redacted():
    try:
        raise RuntimeError(f"failed with {SECRET}")
    except RuntimeError:
        import sys

        entry = format_record("oops", exc_info=sys.exc_info())
    assert SECRET not in entry["exception"]


def test_structured_extras_are_included():
    entry = format_record("message_processed", wa_message_id="wamid.1", replied=True)
    assert entry["wa_message_id"] == "wamid.1"
    assert entry["replied"] is True
    assert entry["level"] == "ERROR"


def test_mask_phone():
    assert mask_phone("15551234567") == "***4567"
    assert mask_phone(None) is None
