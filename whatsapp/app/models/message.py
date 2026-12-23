"""Internal message models (independent of Meta's payload shape)."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class MessageDirection(StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class MessageStatus(StrEnum):
    RECEIVED = "received"  # inbound: claimed, waiting to be processed
    PROCESSED = "processed"  # inbound: handled successfully
    IGNORED = "ignored"  # inbound: unsupported type / blocked customer
    FAILED = "failed"  # inbound: processing raised an error
    SENT = "sent"  # outbound: accepted by the Cloud API


class InboundMessage(BaseModel):
    """A normalised incoming WhatsApp message."""

    wa_message_id: str
    wa_id: str
    display_name: str | None = None
    message_type: str
    text: str | None = None
    timestamp: datetime
    phone_number_id: str
