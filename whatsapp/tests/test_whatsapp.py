"""WhatsAppService against a mocked Cloud API (httpx.MockTransport)."""

import json

import httpx
import pytest

from app.services.whatsapp_service import MAX_TEXT_LENGTH, WhatsAppAPIError, WhatsAppService
from tests.conftest import ACCESS_TOKEN, PHONE_NUMBER_ID


def make_service(settings, handler) -> tuple[WhatsAppService, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def recording_handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(recording_handler))
    return WhatsAppService(client, settings), requests


def ok_response(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "messaging_product": "whatsapp",
            "contacts": [{"input": "15551234567", "wa_id": "15551234567"}],
            "messages": [{"id": "wamid.SENT123"}],
        },
    )


async def test_send_text_message_builds_correct_request(settings):
    service, requests = make_service(settings, ok_response)

    message_id = await service.send_text_message("15551234567", "Hello!")

    assert message_id == "wamid.SENT123"
    request = requests[0]
    assert request.method == "POST"
    assert str(request.url) == f"https://graph.facebook.com/v23.0/{PHONE_NUMBER_ID}/messages"
    assert request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"
    assert json.loads(request.content) == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "15551234567",
        "type": "text",
        "text": {"preview_url": False, "body": "Hello!"},
    }


async def test_send_text_message_with_reply_context(settings):
    service, requests = make_service(settings, ok_response)
    await service.send_text_message("15551234567", "Hi", reply_to_message_id="wamid.IN1")
    assert json.loads(requests[0].content)["context"] == {"message_id": "wamid.IN1"}


async def test_api_error_is_parsed(settings):
    def error(_request):
        return httpx.Response(
            400,
            json={
                "error": {
                    "message": "(#131030) Recipient phone number not in allowed list",
                    "type": "OAuthException",
                    "code": 131030,
                    "fbtrace_id": "AbCdEf",
                }
            },
        )

    service, _ = make_service(settings, error)
    with pytest.raises(WhatsAppAPIError) as exc_info:
        await service.send_text_message("15551234567", "Hi")

    exc = exc_info.value
    assert exc.status_code == 400
    assert exc.error_code == 131030
    assert exc.fbtrace_id == "AbCdEf"
    assert not exc.retryable
    assert ACCESS_TOKEN not in str(exc)


async def test_expired_token_error(settings):
    def expired(_request):
        return httpx.Response(
            401, json={"error": {"message": "Error validating access token", "code": 190}}
        )

    service, _ = make_service(settings, expired)
    with pytest.raises(WhatsAppAPIError) as exc_info:
        await service.send_text_message("15551234567", "Hi")
    assert exc_info.value.error_code == 190
    assert not exc_info.value.retryable


@pytest.mark.parametrize("status_code", [429, 500, 503])
async def test_rate_limit_and_server_errors_are_retryable(settings, status_code):
    service, _ = make_service(settings, lambda _r: httpx.Response(status_code, text="busy"))
    with pytest.raises(WhatsAppAPIError) as exc_info:
        await service.send_text_message("15551234567", "Hi")
    assert exc_info.value.status_code == status_code
    assert exc_info.value.retryable


async def test_network_error_is_wrapped_and_retryable(settings):
    def boom(request):
        raise httpx.ConnectTimeout("timed out", request=request)

    service, _ = make_service(settings, boom)
    with pytest.raises(WhatsAppAPIError) as exc_info:
        await service.send_text_message("15551234567", "Hi")
    assert exc_info.value.status_code is None
    assert exc_info.value.retryable


async def test_response_without_message_id_raises(settings):
    service, _ = make_service(settings, lambda _r: httpx.Response(200, json={"ok": True}))
    with pytest.raises(WhatsAppAPIError):
        await service.send_text_message("15551234567", "Hi")


@pytest.mark.parametrize("text", ["", "   ", "x" * (MAX_TEXT_LENGTH + 1)])
async def test_invalid_text_rejected_without_calling_api(settings, text):
    service, requests = make_service(settings, ok_response)
    with pytest.raises(ValueError):
        await service.send_text_message("15551234567", text)
    assert requests == []
