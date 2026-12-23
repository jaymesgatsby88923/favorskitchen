"""Webhook processing pipeline.

Request path (fast, before returning 200 to Meta):
  1. extract_inbound_messages: pull messages addressed to OUR phone number
  2. claim_new_messages: atomically record them; duplicates are dropped here

Background (after the 200 has been sent):
  3. process_messages: identify/create customer -> decide reply -> send -> record
"""

import logging
from collections.abc import Sequence

from app.models.message import InboundMessage, MessageStatus
from app.models.webhook import WebhookPayload
from app.repositories.message_repository import MessageRepository
from app.services.customer_service import CustomerService
from app.services.message_handler import MessageHandler
from app.services.whatsapp_service import WhatsAppAPIError, WhatsAppService
from app.utils.logging import mask_phone

logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 500


class WebhookService:
    def __init__(
        self,
        *,
        phone_number_id: str,
        message_repository: MessageRepository,
        customer_service: CustomerService,
        message_handler: MessageHandler,
        whatsapp: WhatsAppService,
    ) -> None:
        self._phone_number_id = phone_number_id
        self._messages = message_repository
        self._customers = customer_service
        self._handler = message_handler
        self._whatsapp = whatsapp

    # ---------------------------------------------------------------- request path

    def extract_inbound_messages(self, payload: WebhookPayload) -> list[InboundMessage]:
        for value in payload.message_changes():
            if value.statuses:
                # Delivery/read receipts for messages we sent. Tracked in Phase 2.
                logger.debug("webhook_statuses_ignored", extra={"count": len(value.statuses)})
            if value.errors:
                logger.warning("webhook_errors_reported", extra={"errors": value.errors})

        messages: list[InboundMessage] = []
        seen: set[str] = set()
        for message in payload.inbound_messages():
            if message.phone_number_id != self._phone_number_id:
                # Another number on the WABA, or Meta's dashboard "Test" sample payload.
                logger.info(
                    "webhook_message_other_phone_number_ignored",
                    extra={"wa_message_id": message.wa_message_id},
                )
                continue
            if message.wa_message_id in seen:
                continue
            seen.add(message.wa_message_id)
            messages.append(message)
        return messages

    async def claim_new_messages(self, messages: Sequence[InboundMessage]) -> list[InboundMessage]:
        """Record messages and return only those not seen before.

        Raises if the database is unavailable. The route then returns a 5xx so
        Meta redelivers later instead of the message being lost.
        """
        if not messages:
            return []
        claimed_ids = await self._messages.claim_inbound(messages)
        for message in messages:
            if message.wa_message_id not in claimed_ids:
                logger.info(
                    "webhook_duplicate_message_skipped",
                    extra={"wa_message_id": message.wa_message_id},
                )
        return [m for m in messages if m.wa_message_id in claimed_ids]

    # ------------------------------------------------------------------ background

    async def process_messages(self, messages: Sequence[InboundMessage]) -> None:
        # Sequential, so a customer's messages are handled in the order received.
        for message in messages:
            await self.process_message(message)

    async def process_message(self, message: InboundMessage) -> None:
        log_ctx = {
            "wa_message_id": message.wa_message_id,
            "wa_id": mask_phone(message.wa_id),
            "message_type": message.message_type,
        }
        customer_id = None
        try:
            result = await self._customers.identify_or_create(message)
            customer = result.customer
            customer_id = customer.id

            if not self._handler.supports(message):
                logger.info("message_unsupported_type_ignored", extra=log_ctx)
                await self._messages.mark_inbound(
                    message.wa_message_id, MessageStatus.IGNORED, customer_id=customer_id
                )
                return

            if not customer.is_active:
                logger.info("message_from_inactive_customer_ignored", extra=log_ctx)
                await self._messages.mark_inbound(
                    message.wa_message_id, MessageStatus.IGNORED, customer_id=customer_id
                )
                return

            reply = await self._handler.handle(message, customer, is_new_customer=result.created)
            if reply is not None:
                outbound_id = await self._whatsapp.send_text_message(message.wa_id, reply.text)
                await self._messages.record_outbound(
                    wa_message_id=outbound_id,
                    wa_id=message.wa_id,
                    phone_number_id=message.phone_number_id,
                    message_type="text",
                    body=reply.text,
                    customer_id=customer_id,
                    reply_to_wa_message_id=message.wa_message_id,
                )

            await self._messages.mark_inbound(
                message.wa_message_id, MessageStatus.PROCESSED, customer_id=customer_id
            )
            logger.info("message_processed", extra={**log_ctx, "replied": reply is not None})

        except WhatsAppAPIError as exc:
            logger.error("message_reply_failed", extra={**log_ctx, **exc.log_fields()})
            await self._mark_failed(message, customer_id, f"WhatsAppAPIError: {exc}")
        except Exception as exc:  # never let one message crash the worker
            logger.exception("message_processing_failed", extra=log_ctx)
            await self._mark_failed(message, customer_id, f"{type(exc).__name__}: {exc}")

    async def _mark_failed(self, message: InboundMessage, customer_id, error: str) -> None:
        try:
            await self._messages.mark_inbound(
                message.wa_message_id,
                MessageStatus.FAILED,
                customer_id=customer_id,
                error=error[:MAX_ERROR_LENGTH],
            )
        except Exception:
            logger.exception(
                "message_mark_failed_error", extra={"wa_message_id": message.wa_message_id}
            )
