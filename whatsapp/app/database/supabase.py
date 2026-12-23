"""Supabase client factory.

The backend uses the service-role key, which bypasses Row Level Security.
It must only ever be used server-side and never sent to a browser or phone.
"""

from supabase import AsyncClient, acreate_client

from app.config import Settings


async def create_supabase_client(settings: Settings) -> AsyncClient:
    return await acreate_client(
        settings.supabase_url,
        settings.supabase_service_role_key.get_secret_value(),
    )
