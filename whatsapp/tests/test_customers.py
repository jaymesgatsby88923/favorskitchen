"""Customer service, conversation handler and payload extraction."""

from datetime import UTC, datetime
from uuid import uuid4

from app.models.customer import Customer
from app.models.webhook import WebhookPayload
from app.services.customer_service import CustomerService
from app.services.message_handler import MessageHandler
from tests.conftest import (
    CUSTOMER_WA_ID,
    PHONE_NUMBER_ID,
    FakeCustomerRepository,
    inbound_message,
    text_message,
    webhook_payload,
)


def make_customer(first_name: str | None = "Jane") -> Customer:
    now = datetime.now(tz=UTC)
    return Customer(id=uuid4(), wa_id=CUSTOMER_WA_ID, first_name=first_name, created_at=now, last_interaction_at=now)


# ----------------------------------------------------------- payload extraction


def test_extracts_all_required_fields():
    payload = WebhookPayload.model_validate(
        webhook_payload([text_message("Hi there", message_id="wamid.X", timestamp="1766448000")])
    )
    [message] = list(payload.inbound_messages())

    assert message.wa_id == CUSTOMER_WA_ID
    assert message.display_name == "Jane Doe"
    assert message.wa_message_id == "wamid.X"
    assert message.message_type == "text"
    assert message.text == "Hi there"
    assert message.timestamp == datetime.fromtimestamp(1766448000, tz=UTC)
    assert message.phone_number_id == PHONE_NUMBER_ID


def test_unknown_extra_fields_do_not_break_parsing():
    raw = webhook_payload([text_message()])
    raw["entry"][0]["changes"][0]["value"]["brand_new_meta_field"] = {"x": 1}
    raw["entry"][0]["changes"][0]["value"]["messages"][0]["context"] = {"from": "1", "id": "wamid.CTX"}
    payload = WebhookPayload.model_validate(raw)
    assert len(list(payload.inbound_messages())) == 1


def test_non_message_fields_are_skipped():
    raw = {
        "object": "whatsapp_business_account",
        "entry": [{"id": "1", "changes": [{"field": "account_update", "value": {"event": "VERIFIED"}}]}],
    }
    payload = WebhookPayload.model_validate(raw)
    assert list(payload.inbound_messages()) == []


def test_bad_timestamp_falls_back_to_now():
    payload = WebhookPayload.model_validate(webhook_payload([text_message(timestamp="not-a-number")]))
    [message] = list(payload.inbound_messages())
    assert abs((datetime.now(tz=UTC) - message.timestamp).total_seconds()) < 5


# --------------------------------------------------------------- customer service


async def test_new_customer_is_created_then_updated():
    repo = FakeCustomerRepository()
    service = CustomerService(repo)

    first = await service.identify_or_create(inbound_message())
    assert first.created
    assert first.customer.first_name == "Jane"

    later = datetime(2026, 1, 1, tzinfo=UTC)
    second = await service.identify_or_create(inbound_message(wa_message_id="wamid.2", timestamp=later))
    assert not second.created
    assert second.customer.id == first.customer.id
    assert second.customer.last_interaction_at == later


# ------------------------------------------------------------- message handler


async def test_handler_welcomes_new_customer_by_first_name():
    reply = await MessageHandler().handle(inbound_message(), make_customer(), is_new_customer=True)
    assert reply is not None
    assert reply.text.startswith("Hi Jane! 👋 Welcome to Favor's Kitchen.")


async def test_handler_welcomes_back_returning_customer():
    reply = await MessageHandler().handle(inbound_message(), make_customer(), is_new_customer=False)
    assert reply is not None
    assert "welcome back" in reply.text


async def test_handler_without_name():
    reply = await MessageHandler().handle(inbound_message(), make_customer(first_name=None), is_new_customer=True)
    assert reply is not None
    assert reply.text.startswith("Hi! 👋")


async def test_handler_ignores_unsupported_types():
    message = inbound_message(message_type="sticker", text=None)
    handler = MessageHandler()
    assert not handler.supports(message)
    assert await handler.handle(message, make_customer(), is_new_customer=True) is None
