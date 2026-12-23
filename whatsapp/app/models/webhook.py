"""Pydantic models for Meta's WhatsApp webhook payload.

Reference shape (abridged):

    {
      "object": "whatsapp_business_account",
      "entry": [{
        "id": "<WABA_ID>",
        "changes": [{
          "field": "messages",
          "value": {
            "messaging_product": "whatsapp",
            "metadata": {"display_phone_number": "...", "phone_number_id": "..."},
            "contacts": [{"profile": {"name": "Jane"}, "wa_id": "15551234567"}],
            "messages": [{"from": "15551234567", "id": "wamid...", "timestamp": "1700000000",
                          "type": "text", "text": {"body": "Hi"}}],
            "statuses": [...]
          }
        }]
      }]
    }

Models allow extra fields so new fields from Meta never break validation.
"""

import logging
from collections.abc import Iterator
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.message import InboundMessage

logger = logging.getLogger(__name__)

WHATSAPP_OBJECT = "whatsapp_business_account"
MESSAGES_FIELD = "messages"


class _MetaModel(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class Profile(_MetaModel):
    name: str | None = None


class Contact(_MetaModel):
    wa_id: str
    profile: Profile | None = None


class Metadata(_MetaModel):
    display_phone_number: str | None = None
    phone_number_id: str


class TextContent(_MetaModel):
    body: str


class Message(_MetaModel):
    sender: str = Field(alias="from")
    id: str
    timestamp: str
    type: str
    text: TextContent | None = None


class Status(_MetaModel):
    id: str
    status: str
    recipient_id: str | None = None
    timestamp: str | None = None


class ChangeValue(_MetaModel):
    messaging_product: str | None = None
    metadata: Metadata | None = None
    contacts: list[Contact] = Field(default_factory=list)
    messages: list[Message] = Field(default_factory=list)
    statuses: list[Status] = Field(default_factory=list)
    errors: list[dict] = Field(default_factory=list)


class Change(_MetaModel):
    field: str
    value: ChangeValue


class Entry(_MetaModel):
    id: str
    changes: list[Change] = Field(default_factory=list)


class WebhookPayload(_MetaModel):
    object: str
    entry: list[Entry] = Field(default_factory=list)

    def message_changes(self) -> Iterator[ChangeValue]:
        for entry in self.entry:
            for change in entry.changes:
                if change.field == MESSAGES_FIELD:
                    yield change.value

    def inbound_messages(self) -> Iterator[InboundMessage]:
        """Flatten the payload into normalised inbound messages."""
        for value in self.message_changes():
            if value.metadata is None:
                continue
            names = {
                contact.wa_id: contact.profile.name if contact.profile else None
                for contact in value.contacts
            }
            for message in value.messages:
                yield InboundMessage(
                    wa_message_id=message.id,
                    wa_id=message.sender,
                    display_name=names.get(message.sender),
                    message_type=message.type,
                    text=message.text.body if message.text else None,
                    timestamp=_parse_timestamp(message.timestamp),
                    phone_number_id=value.metadata.phone_number_id,
                )


def _parse_timestamp(raw: str) -> datetime:
    try:
        return datetime.fromtimestamp(int(raw), tz=UTC)
    except (TypeError, ValueError, OverflowError, OSError):
        logger.warning("webhook_invalid_timestamp")
        return datetime.now(tz=UTC)
