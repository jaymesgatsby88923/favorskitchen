"""Shared test fixtures: settings, in-memory fakes and payload builders.

No network or database is touched: Supabase repositories and the WhatsApp
client are replaced with in-memory fakes that behave like the real thing
(including the UNIQUE wa_message_id constraint).
"""

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.models.customer import Customer, CustomerUpsertResult
from app.models.message import InboundMessage, MessageStatus
from app.services.customer_service import CustomerService
from app.services.message_handler import MessageHandler
from app.services.webhook_service import WebhookService
from app.utils.security import compute_signature

APP_SECRET = "test-app-secret-123"
VERIFY_TOKEN = "test-verify-token-456"
ACCESS_TOKEN = "test-access-token-789"
PHONE_NUMBER_ID = "111222333444555"
CUSTOMER_WA_ID = "15551234567"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        log_level="DEBUG",
        whatsapp_access_token=ACCESS_TOKEN,
        whatsapp_phone_number_id=PHONE_NUMBER_ID,
        whatsapp_business_account_id="999888777",
        whatsapp_verify_token=VERIFY_TOKEN,
        whatsapp_app_secret=APP_SECRET,
        whatsapp_api_version="v23.0",
        supabase_url="https://example.supabase.co",
        supabase_service_role_key="test-service-role-key",
    )


# --------------------------------------------------------------------------- fakes


class FakeMessageRepository:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.fail_claim = False

    async def claim_inbound(self, messages):
        if self.fail_claim:
            raise ConnectionError("database unavailable")
        claimed = set()
        for m in messages:
            if m.wa_message_id not in self.rows:
                self.rows[m.wa_message_id] = {
                    "direction": "inbound",
                    "wa_id": m.wa_id,
                    "message_type": m.message_type,
                    "body": m.text,
                    "status": MessageStatus.RECEIVED,
                }
                claimed.add(m.wa_message_id)
        return claimed

    async def mark_inbound(self, wa_message_id, status, *, customer_id=None, error=None):
        row = self.rows[wa_message_id]
        row["status"] = status
        row["error"] = error
        if customer_id is not None:
            row["customer_id"] = customer_id

    async def record_outbound(self, *, wa_message_id, **fields):
        self.rows.setdefault(
            wa_message_id, {"direction": "outbound", "status": MessageStatus.SENT, **fields}
        )

    def inbound(self) -> dict[str, dict[str, Any]]:
        return {k: v for k, v in self.rows.items() if v["direction"] == "inbound"}

    def outbound(self) -> dict[str, dict[str, Any]]:
        return {k: v for k, v in self.rows.items() if v["direction"] == "outbound"}


class FakeCustomerRepository:
    def __init__(self) -> None:
        self.customers: dict[str, Customer] = {}

    async def upsert_from_whatsapp(self, wa_id, display_name, interacted_at):
        existing = self.customers.get(wa_id)
        if existing is None:
            first = display_name.split()[0] if display_name and display_name.strip() else None
            customer = Customer(
                id=uuid4(),
                wa_id=wa_id,
                display_name=display_name,
                first_name=first,
                created_at=datetime.now(tz=UTC),
                last_interaction_at=interacted_at,
            )
            self.customers[wa_id] = customer
            return CustomerUpsertResult(customer=customer, created=True)
        updated = existing.model_copy(
            update={
                "display_name": display_name or existing.display_name,
                "last_interaction_at": max(existing.last_interaction_at, interacted_at),
            }
        )
        self.customers[wa_id] = updated
        return CustomerUpsertResult(customer=updated, created=False)


class FakeWhatsAppService:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.error: Exception | None = None

    async def send_text_message(self, recipient, message, **kwargs):
        if self.error is not None:
            raise self.error
        message_id = f"wamid.OUT{len(self.sent) + 1}"
        self.sent.append({"to": recipient, "text": message, "id": message_id})
        return message_id


@pytest.fixture
def message_repo() -> FakeMessageRepository:
    return FakeMessageRepository()


@pytest.fixture
def customer_repo() -> FakeCustomerRepository:
    return FakeCustomerRepository()


@pytest.fixture
def whatsapp() -> FakeWhatsAppService:
    return FakeWhatsAppService()


@pytest.fixture
def webhook_service(message_repo, customer_repo, whatsapp) -> WebhookService:
    return WebhookService(
        phone_number_id=PHONE_NUMBER_ID,
        message_repository=message_repo,
        customer_service=CustomerService(customer_repo),
        message_handler=MessageHandler(),
        whatsapp=whatsapp,
    )


@pytest.fixture
def client(settings, webhook_service) -> TestClient:
    app = create_app(settings=settings, webhook_service=webhook_service)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


# ------------------------------------------------------------------ payload builders


def text_message(
    body: str = "Hi",
    *,
    message_id: str = "wamid.IN1",
    wa_id: str = CUSTOMER_WA_ID,
    timestamp: str = "1766448000",
) -> dict[str, Any]:
    return {
        "from": wa_id,
        "id": message_id,
        "timestamp": timestamp,
        "type": "text",
        "text": {"body": body},
    }


def webhook_payload(
    messages: list[dict[str, Any]] | None = None,
    *,
    name: str | None = "Jane Doe",
    wa_id: str = CUSTOMER_WA_ID,
    phone_number_id: str = PHONE_NUMBER_ID,
    statuses: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    value: dict[str, Any] = {
        "messaging_product": "whatsapp",
        "metadata": {"display_phone_number": "15550000000", "phone_number_id": phone_number_id},
    }
    if messages is not None:
        value["contacts"] = [{"profile": {"name": name}, "wa_id": wa_id}] if name else [{"wa_id": wa_id}]
        value["messages"] = messages
    if statuses is not None:
        value["statuses"] = statuses
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "999888777", "changes": [{"field": "messages", "value": value}]}],
    }


def signed_post(client: TestClient, payload: dict[str, Any] | bytes, secret: str = APP_SECRET):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    return client.post(
        "/webhook/whatsapp",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": compute_signature(secret, body),
        },
    )


def inbound_message(**overrides) -> InboundMessage:
    data = {
        "wa_message_id": "wamid.IN1",
        "wa_id": CUSTOMER_WA_ID,
        "display_name": "Jane Doe",
        "message_type": "text",
        "text": "Hi",
        "timestamp": datetime(2025, 12, 23, tzinfo=UTC),
        "phone_number_id": PHONE_NUMBER_ID,
    }
    data.update(overrides)
    return InboundMessage(**data)
