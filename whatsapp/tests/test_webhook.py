"""End-to-end tests for GET/POST /webhook/whatsapp (with in-memory fakes)."""

import json

from app.models.message import MessageStatus
from app.services.whatsapp_service import WhatsAppAPIError
from tests.conftest import (
    APP_SECRET,
    CUSTOMER_WA_ID,
    VERIFY_TOKEN,
    signed_post,
    text_message,
    webhook_payload,
)

# ------------------------------------------------------------------ health


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# ------------------------------------------------------------ verification (GET)


def test_verification_returns_challenge_as_plain_text(client):
    response = client.get(
        "/webhook/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": VERIFY_TOKEN, "hub.challenge": "1158201444"},
    )
    assert response.status_code == 200
    assert response.text == "1158201444"
    assert response.headers["content-type"].startswith("text/plain")


def test_verification_wrong_token_is_403(client):
    response = client.get(
        "/webhook/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "123"},
    )
    assert response.status_code == 403


def test_verification_wrong_mode_is_403(client):
    response = client.get(
        "/webhook/whatsapp",
        params={"hub.mode": "unsubscribe", "hub.verify_token": VERIFY_TOKEN, "hub.challenge": "123"},
    )
    assert response.status_code == 403


def test_verification_missing_params_is_403(client):
    assert client.get("/webhook/whatsapp").status_code == 403


# ------------------------------------------------------------- signature (POST)


def test_missing_signature_is_rejected(client, message_repo, whatsapp):
    response = client.post("/webhook/whatsapp", json=webhook_payload([text_message()]))
    assert response.status_code == 403
    assert message_repo.rows == {}
    assert whatsapp.sent == []


def test_invalid_signature_is_rejected(client, message_repo, whatsapp):
    response = signed_post(client, webhook_payload([text_message()]), secret="not-the-secret")
    assert response.status_code == 403
    assert message_repo.rows == {}
    assert whatsapp.sent == []


def test_body_modified_after_signing_is_rejected(client, message_repo):
    from app.utils.security import compute_signature

    original = json.dumps(webhook_payload([text_message("Hi")])).encode()
    tampered = json.dumps(webhook_payload([text_message("Hi!!")])).encode()
    response = client.post(
        "/webhook/whatsapp",
        content=tampered,
        headers={"X-Hub-Signature-256": compute_signature(APP_SECRET, original)},
    )
    assert response.status_code == 403
    assert message_repo.rows == {}


# ------------------------------------------------------------ happy path (POST)


def test_text_message_creates_customer_and_replies(client, message_repo, customer_repo, whatsapp):
    response = signed_post(client, webhook_payload([text_message("Hi")]))

    assert response.status_code == 200
    assert response.json() == {"status": "received"}

    # Customer created from the sender's wa_id and profile name
    customer = customer_repo.customers[CUSTOMER_WA_ID]
    assert customer.display_name == "Jane Doe"
    assert customer.first_name == "Jane"

    # One automated reply to the sender
    assert len(whatsapp.sent) == 1
    assert whatsapp.sent[0]["to"] == CUSTOMER_WA_ID
    assert "Welcome to Favor's Kitchen" in whatsapp.sent[0]["text"]
    assert "Jane" in whatsapp.sent[0]["text"]

    # Inbound recorded + processed, outbound recorded against the inbound message
    inbound = message_repo.inbound()["wamid.IN1"]
    assert inbound["status"] == MessageStatus.PROCESSED
    assert inbound["body"] == "Hi"
    assert inbound["customer_id"] == customer.id
    outbound = message_repo.outbound()["wamid.OUT1"]
    assert outbound["reply_to_wa_message_id"] == "wamid.IN1"
    assert outbound["customer_id"] == customer.id


def test_returning_customer_gets_welcome_back(client, customer_repo, whatsapp):
    signed_post(client, webhook_payload([text_message("Hi", message_id="wamid.A")]))
    signed_post(client, webhook_payload([text_message("Hello again", message_id="wamid.B")]))

    assert len(customer_repo.customers) == 1
    assert len(whatsapp.sent) == 2
    assert "welcome back" in whatsapp.sent[1]["text"]


def test_message_without_profile_name(client, customer_repo, whatsapp):
    signed_post(client, webhook_payload([text_message()], name=None))
    assert customer_repo.customers[CUSTOMER_WA_ID].display_name is None
    assert whatsapp.sent[0]["text"].startswith("Hi! 👋")


# ---------------------------------------------------------------- idempotency


def test_duplicate_webhook_is_processed_once(client, message_repo, customer_repo, whatsapp):
    payload = webhook_payload([text_message("Hi", message_id="wamid.DUP")])

    first = signed_post(client, payload)
    second = signed_post(client, payload)
    third = signed_post(client, payload)

    assert first.status_code == second.status_code == third.status_code == 200
    assert len(message_repo.inbound()) == 1
    assert len(customer_repo.customers) == 1
    assert len(whatsapp.sent) == 1
    assert len(message_repo.outbound()) == 1


def test_duplicate_message_within_one_payload_is_processed_once(client, message_repo, whatsapp):
    msg = text_message("Hi", message_id="wamid.SAME")
    signed_post(client, webhook_payload([msg, msg]))
    assert len(message_repo.inbound()) == 1
    assert len(whatsapp.sent) == 1


def test_multiple_messages_in_one_payload_each_processed(client, message_repo, whatsapp):
    signed_post(
        client,
        webhook_payload([text_message("Hi", message_id="wamid.1"), text_message("Hey", message_id="wamid.2")]),
    )
    assert set(message_repo.inbound()) == {"wamid.1", "wamid.2"}
    assert len(whatsapp.sent) == 2


# ------------------------------------------------------- unsupported / ignored


def test_unsupported_message_type_logged_not_crashed(client, message_repo, customer_repo, whatsapp):
    image = {
        "from": CUSTOMER_WA_ID,
        "id": "wamid.IMG",
        "timestamp": "1766448000",
        "type": "image",
        "image": {"id": "media-id", "mime_type": "image/jpeg"},
    }
    response = signed_post(client, webhook_payload([image]))

    assert response.status_code == 200
    assert whatsapp.sent == []
    assert message_repo.inbound()["wamid.IMG"]["status"] == MessageStatus.IGNORED
    # Still counts as an interaction
    assert CUSTOMER_WA_ID in customer_repo.customers


def test_status_updates_are_acknowledged_and_ignored(client, message_repo, whatsapp):
    payload = webhook_payload(
        statuses=[{"id": "wamid.OUT1", "status": "delivered", "timestamp": "1766448000", "recipient_id": CUSTOMER_WA_ID}]
    )
    response = signed_post(client, payload)
    assert response.status_code == 200
    assert message_repo.rows == {}
    assert whatsapp.sent == []


def test_message_for_another_phone_number_is_ignored(client, message_repo, whatsapp):
    # e.g. Meta dashboard "Test" sample payloads use a dummy phone_number_id
    response = signed_post(client, webhook_payload([text_message()], phone_number_id="123456123"))
    assert response.status_code == 200
    assert message_repo.rows == {}
    assert whatsapp.sent == []


def test_blocked_customer_gets_no_reply(client, customer_repo, message_repo, whatsapp):
    signed_post(client, webhook_payload([text_message(message_id="wamid.A")]))
    wa_customer = customer_repo.customers[CUSTOMER_WA_ID]
    customer_repo.customers[CUSTOMER_WA_ID] = wa_customer.model_copy(update={"status": "blocked"})

    signed_post(client, webhook_payload([text_message(message_id="wamid.B")]))
    assert len(whatsapp.sent) == 1
    assert message_repo.inbound()["wamid.B"]["status"] == MessageStatus.IGNORED


def test_non_whatsapp_object_is_ignored(client, message_repo):
    response = signed_post(client, {"object": "page", "entry": []})
    assert response.status_code == 200
    assert response.json() == {"status": "ignored"}
    assert message_repo.rows == {}


def test_malformed_but_signed_payload_returns_200(client, message_repo):
    response = signed_post(client, b'{"not": "a webhook"}')
    assert response.status_code == 200
    assert response.json() == {"status": "ignored"}
    assert message_repo.rows == {}


def test_invalid_json_but_signed_returns_200(client):
    response = signed_post(client, b"this is not json")
    assert response.status_code == 200


def test_oversized_payload_rejected(client):
    response = client.post(
        "/webhook/whatsapp",
        content=b"x" * 1_000_001,
        headers={"X-Hub-Signature-256": "sha256=00"},
    )
    assert response.status_code == 413


# --------------------------------------------------------------------- failures


def test_reply_failure_marks_message_failed(client, message_repo, whatsapp):
    whatsapp.error = WhatsAppAPIError("Recipient not in allowed list", status_code=400, error_code=131030)
    response = signed_post(client, webhook_payload([text_message()]))

    assert response.status_code == 200  # Meta already got its 200
    row = message_repo.inbound()["wamid.IN1"]
    assert row["status"] == MessageStatus.FAILED
    assert row["error"] == "WhatsAppAPIError: Recipient not in allowed list"


def test_unexpected_error_marks_message_failed(client, message_repo, whatsapp):
    whatsapp.error = RuntimeError("boom")
    signed_post(client, webhook_payload([text_message()]))
    assert message_repo.inbound()["wamid.IN1"]["status"] == MessageStatus.FAILED


def test_database_down_returns_500_so_meta_retries(client, message_repo, whatsapp):
    message_repo.fail_claim = True
    response = signed_post(client, webhook_payload([text_message()]))
    assert response.status_code == 500
    assert whatsapp.sent == []

    # Meta redelivers once the database is back -> processed exactly once
    message_repo.fail_claim = False
    response = signed_post(client, webhook_payload([text_message()]))
    assert response.status_code == 200
    assert len(whatsapp.sent) == 1
