"""Conversation logic: decides what to say back to a customer.

This is deliberately separate from webhook routing and from the WhatsApp API
client. Phase 4 (menu of actions), shopping, orders and so on are added here
without touching the webhook.
"""

from dataclasses import dataclass

from app.models.customer import Customer
from app.models.message import InboundMessage

SUPPORTED_MESSAGE_TYPES = frozenset({"text"})

BUSINESS_NAME = "Favor's Kitchen"

NEW_CUSTOMER_GREETING = (
    "Hi{name}! 👋 Welcome to {business}.\n\n"
    "Thanks for messaging us. We're getting WhatsApp ordering ready and "
    "you'll be able to shop with us right here very soon."
)

RETURNING_CUSTOMER_GREETING = (
    "Hi{name}, welcome back to {business}! 👋\n\n"
    "WhatsApp ordering is coming soon. Thanks for your patience."
)


@dataclass(frozen=True)
class Reply:
    text: str


class MessageHandler:
    def supports(self, message: InboundMessage) -> bool:
        return message.message_type in SUPPORTED_MESSAGE_TYPES

    async def handle(
        self,
        message: InboundMessage,
        customer: Customer,
        *,
        is_new_customer: bool,
    ) -> Reply | None:
        """Return the reply to send, or None to stay silent."""
        if not self.supports(message):
            return None
        return Reply(text=self._welcome(customer, is_new_customer))

    @staticmethod
    def _welcome(customer: Customer, is_new_customer: bool) -> str:
        name = f" {customer.first_name}" if customer.first_name else ""
        template = NEW_CUSTOMER_GREETING if is_new_customer else RETURNING_CUSTOMER_GREETING
        return template.format(name=name, business=BUSINESS_NAME)
