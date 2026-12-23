"""Data access for the `customers` table."""

from datetime import datetime

from supabase import AsyncClient

from app.models.customer import Customer, CustomerUpsertResult

TABLE = "customers"
UPSERT_FUNCTION = "upsert_whatsapp_customer"


class CustomerRepository:
    def __init__(self, client: AsyncClient) -> None:
        self._client = client

    async def upsert_from_whatsapp(
        self,
        wa_id: str,
        display_name: str | None,
        interacted_at: datetime,
    ) -> CustomerUpsertResult:
        """Create the customer if new, otherwise refresh name + last interaction.

        Uses a Postgres function (see migrations/001_initial_schema.sql) so the
        insert-or-update is atomic and tells us whether the row was created.
        """
        response = await self._client.rpc(
            UPSERT_FUNCTION,
            {
                "p_wa_id": wa_id,
                "p_display_name": display_name,
                "p_interacted_at": interacted_at.isoformat(),
            },
        ).execute()
        data = response.data
        row = data[0] if isinstance(data, list) else data
        if not row:
            raise RuntimeError(f"{UPSERT_FUNCTION} returned no data")
        return CustomerUpsertResult(
            customer=Customer.model_validate(row["customer"]),
            created=bool(row["created"]),
        )

    async def get_by_wa_id(self, wa_id: str) -> Customer | None:
        response = await (
            self._client.table(TABLE).select("*").eq("wa_id", wa_id).limit(1).execute()
        )
        rows = response.data or []
        return Customer.model_validate(rows[0]) if rows else None
