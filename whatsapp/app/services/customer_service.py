"""Customer business logic.

Customers are identified purely by their WhatsApp ID: no passwords and no
registration. Phase 3 adds delivery addresses here.
"""

import logging

from app.models.customer import CustomerUpsertResult
from app.models.message import InboundMessage
from app.repositories.customer_repository import CustomerRepository
from app.utils.logging import mask_phone

logger = logging.getLogger(__name__)


class CustomerService:
    def __init__(self, repository: CustomerRepository) -> None:
        self._repository = repository

    async def identify_or_create(self, message: InboundMessage) -> CustomerUpsertResult:
        """Find the sender's customer record (creating it if new) and touch last_interaction_at."""
        result = await self._repository.upsert_from_whatsapp(
            wa_id=message.wa_id,
            display_name=message.display_name,
            interacted_at=message.timestamp,
        )
        logger.info(
            "customer_created" if result.created else "customer_updated",
            extra={"customer_id": str(result.customer.id), "wa_id": mask_phone(message.wa_id)},
        )
        return result
