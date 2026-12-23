"""Data access for the `whatsapp_messages` table.

Idempotency: `wa_message_id` is UNIQUE. Incoming messages are "claimed" with
INSERT ... ON CONFLICT DO NOTHING; only rows that were actually inserted are
returned, so a message Meta delivers twice is only ever processed once.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from supabase import AsyncClient

from app.models.message import InboundMessage, MessageDirection, MessageStatus

TABLE = "whatsapp_messages"


class MessageRepository:
    def __init__(self, client: AsyncClient) -> None:
        self._client = client

    async def claim_inbound(self, messages: Sequence[InboundMessage]) -> set[str]:
        """Insert new inbound messages; return the wa_message_ids that were new.

        Runs as one atomic statement, so concurrent deliveries of the same
        message cannot both claim it.
        """
        if not messages:
            return set()
        rows = [
            {
                "wa_message_id": m.wa_message_id,
                "direction": MessageDirection.INBOUND.value,
                "wa_id": m.wa_id,
                "phone_number_id": m.phone_number_id,
                "message_type": m.message_type,
                "body": m.text,
                "status": MessageStatus.RECEIVED.value,
                "wa_timestamp": m.timestamp.isoformat(),
            }
            for m in messages
        ]
        response = await (
            self._client.table(TABLE)
            .upsert(rows, on_conflict="wa_message_id", ignore_duplicates=True)
            .execute()
        )
        return {row["wa_message_id"] for row in response.data or []}

    async def mark_inbound(
        self,
        wa_message_id: str,
        status: MessageStatus,
        *,
        customer_id: UUID | None = None,
        error: str | None = None,
    ) -> None:
        update: dict[str, object] = {
            "status": status.value,
            "processed_at": datetime.now(tz=UTC).isoformat(),
            "error": error,
        }
        if customer_id is not None:
            update["customer_id"] = str(customer_id)
        await (
            self._client.table(TABLE)
            .update(update)
            .eq("wa_message_id", wa_message_id)
            .eq("direction", MessageDirection.INBOUND.value)
            .execute()
        )

    async def record_outbound(
        self,
        *,
        wa_message_id: str,
        wa_id: str,
        phone_number_id: str,
        message_type: str,
        body: str | None,
        customer_id: UUID | None,
        reply_to_wa_message_id: str | None,
    ) -> None:
        await (
            self._client.table(TABLE)
            .upsert(
                {
                    "wa_message_id": wa_message_id,
                    "direction": MessageDirection.OUTBOUND.value,
                    "wa_id": wa_id,
                    "phone_number_id": phone_number_id,
                    "message_type": message_type,
                    "body": body,
                    "customer_id": str(customer_id) if customer_id else None,
                    "reply_to_wa_message_id": reply_to_wa_message_id,
                    "status": MessageStatus.SENT.value,
                    "wa_timestamp": datetime.now(tz=UTC).isoformat(),
                },
                on_conflict="wa_message_id",
                ignore_duplicates=True,
            )
            .execute()
        )
