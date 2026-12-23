"""Customer models."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel


class CustomerStatus(StrEnum):
    ACTIVE = "active"
    BLOCKED = "blocked"


class Customer(BaseModel):
    id: UUID
    wa_id: str
    display_name: str | None = None
    first_name: str | None = None
    status: CustomerStatus = CustomerStatus.ACTIVE
    created_at: datetime
    last_interaction_at: datetime

    @property
    def is_active(self) -> bool:
        return self.status == CustomerStatus.ACTIVE


class CustomerUpsertResult(BaseModel):
    customer: Customer
    created: bool
