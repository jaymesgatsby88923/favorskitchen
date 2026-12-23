"""Structured (JSON) logging with secret redaction.

- Every log line is a single JSON object, which Render's log viewer handles well.
- Known secret values (access token, app secret, verify token, Supabase key) are
  replaced with "[REDACTED]" wherever they appear, including in tracebacks and
  in uvicorn's access log (Meta sends the verify token in the query string).
- Phone numbers should be passed through `mask_phone()` before logging.
"""

import json
import logging
import re
import sys
from collections.abc import Iterable
from datetime import UTC, datetime

REDACTED = "[REDACTED]"

_STANDARD_RECORD_ATTRS = set(
    logging.LogRecord("", 0, "", 0, "", (), None).__dict__
) | {"message", "asctime", "taskName", "color_message"}

_SENSITIVE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(hub\.verify_token=)[^&\s\"']+"), rf"\1{REDACTED}"),
    (re.compile(r"(access_token=)[^&\s\"']+"), rf"\1{REDACTED}"),
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+"), rf"\1{REDACTED}"),
]


class Redactor:
    def __init__(self, secrets: Iterable[str] = ()) -> None:
        # Ignore very short values so we don't redact random substrings.
        self._secrets = sorted({s for s in secrets if s and len(s) >= 6}, key=len, reverse=True)

    def __call__(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, REDACTED)
        for pattern, replacement in _SENSITIVE_PATTERNS:
            text = pattern.sub(replacement, text)
        return text


class JsonFormatter(logging.Formatter):
    def __init__(self, redactor: Redactor) -> None:
        super().__init__()
        self._redact = redactor

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD_RECORD_ATTRS and not key.startswith("_"):
                entry[key] = value
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return self._redact(json.dumps(entry, default=str))


def configure_logging(level: str = "INFO", secrets: Iterable[str] = ()) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(Redactor(secrets)))

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())

    # Send uvicorn's logs through the same redacting JSON handler.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(name)
        uv_logger.handlers = []
        uv_logger.propagate = True

    # httpx logs every request at INFO; keep it quiet.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def mask_phone(value: str | None) -> str | None:
    """Mask a phone number / wa_id for logging: '15551234567' -> '***4567'."""
    if not value:
        return value
    return f"***{value[-4:]}"
