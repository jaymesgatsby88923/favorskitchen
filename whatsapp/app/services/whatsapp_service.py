"""Outgoing messages through Meta's WhatsApp Cloud API.

Phase 1 only needs `send_text_message`. Templates, interactive messages and
retry handling arrive in Phase 2 and should be added here.
"""

import logging
from typing import Any

import httpx

from app.config import Settings
from app.utils.logging import mask_phone

logger = logging.getLogger(__name__)

MAX_TEXT_LENGTH = 4096  # Cloud API limit for text message bodies


class WhatsAppAPIError(Exception):
    """The Cloud API rejected a request or could not be reached.

    Only safe, non-secret details are kept (status, Meta error code, message).
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: int | None = None,
        error_subcode: int | None = None,
        fbtrace_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.error_subcode = error_subcode
        self.fbtrace_id = fbtrace_id

    @property
    def retryable(self) -> bool:
        """True for failures where trying again later may succeed."""
        if self.status_code is None:  # network error / timeout
            return True
        return self.status_code == 429 or self.status_code >= 500

    def log_fields(self) -> dict[str, Any]:
        return {
            "status_code": self.status_code,
            "error_code": self.error_code,
            "error_subcode": self.error_subcode,
            "fbtrace_id": self.fbtrace_id,
            "retryable": self.retryable,
        }


class WhatsAppService:
    def __init__(self, http_client: httpx.AsyncClient, settings: Settings) -> None:
        self._http = http_client
        self._phone_number_id = settings.whatsapp_phone_number_id
        self._messages_url = (
            f"{settings.whatsapp_graph_base_url.rstrip('/')}/"
            f"{settings.whatsapp_api_version}/{settings.whatsapp_phone_number_id}/messages"
        )
        self._access_token = settings.whatsapp_access_token
        self._timeout = settings.whatsapp_request_timeout_seconds

    @property
    def phone_number_id(self) -> str:
        return self._phone_number_id

    async def send_text_message(
        self,
        recipient: str,
        message: str,
        *,
        reply_to_message_id: str | None = None,
        preview_url: bool = False,
    ) -> str:
        """Send a plain text message. Returns the outgoing WhatsApp message id."""
        if not message or not message.strip():
            raise ValueError("message must not be empty")
        if len(message) > MAX_TEXT_LENGTH:
            raise ValueError(f"message exceeds {MAX_TEXT_LENGTH} characters")

        payload: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient,
            "type": "text",
            "text": {"preview_url": preview_url, "body": message},
        }
        if reply_to_message_id:
            payload["context"] = {"message_id": reply_to_message_id}

        message_id = await self._post_message(payload)
        logger.info(
            "whatsapp_message_sent",
            extra={"to": mask_phone(recipient), "message_type": "text", "wa_message_id": message_id},
        )
        return message_id

    async def _post_message(self, payload: dict[str, Any]) -> str:
        headers = {"Authorization": f"Bearer {self._access_token.get_secret_value()}"}
        try:
            response = await self._http.post(
                self._messages_url, json=payload, headers=headers, timeout=self._timeout
            )
        except httpx.HTTPError as exc:
            raise WhatsAppAPIError(f"Cloud API request failed: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            raise _error_from_response(response)

        try:
            return response.json()["messages"][0]["id"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise WhatsAppAPIError(
                "Cloud API response did not include a message id",
                status_code=response.status_code,
            ) from exc


def _error_from_response(response: httpx.Response) -> WhatsAppAPIError:
    try:
        error = response.json().get("error", {})
    except ValueError:
        error = {}
    return WhatsAppAPIError(
        error.get("message") or f"Cloud API returned HTTP {response.status_code}",
        status_code=response.status_code,
        error_code=error.get("code"),
        error_subcode=error.get("error_subcode"),
        fbtrace_id=error.get("fbtrace_id"),
    )
