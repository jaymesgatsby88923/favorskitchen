"""FastAPI application factory.

Run with:
    uvicorn app.main:create_app --factory --reload
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app import __version__
from app.config import Settings, get_settings
from app.database.supabase import create_supabase_client
from app.repositories.customer_repository import CustomerRepository
from app.repositories.message_repository import MessageRepository
from app.routes import health, webhook
from app.services.customer_service import CustomerService
from app.services.message_handler import MessageHandler
from app.services.webhook_service import WebhookService
from app.services.whatsapp_service import WhatsAppService
from app.utils.logging import configure_logging

logger = logging.getLogger(__name__)


def build_webhook_service(
    settings: Settings, supabase_client, http_client: httpx.AsyncClient
) -> WebhookService:
    return WebhookService(
        phone_number_id=settings.whatsapp_phone_number_id,
        message_repository=MessageRepository(supabase_client),
        customer_service=CustomerService(CustomerRepository(supabase_client)),
        message_handler=MessageHandler(),
        whatsapp=WhatsAppService(http_client, settings),
    )


def create_app(
    settings: Settings | None = None,
    webhook_service: WebhookService | None = None,
) -> FastAPI:
    """Build the app. Tests pass `settings` and a `webhook_service` built from fakes."""
    settings = settings or get_settings()
    configure_logging(settings.log_level, secrets=settings.secret_values())

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if webhook_service is not None:
            yield
            return
        supabase_client = await create_supabase_client(settings)
        async with httpx.AsyncClient(timeout=settings.whatsapp_request_timeout_seconds) as http:
            app.state.webhook_service = build_webhook_service(settings, supabase_client, http)
            logger.info("app_started", extra={"environment": settings.environment})
            yield
        logger.info("app_stopped")

    docs_enabled = not settings.is_production
    app = FastAPI(
        title="Favor's Kitchen WhatsApp API",
        version=__version__,
        description="Webhook backend connecting Favor's Kitchen to the WhatsApp Cloud API.",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.state.settings = settings
    if webhook_service is not None:
        app.state.webhook_service = webhook_service

    app.include_router(health.router)
    app.include_router(webhook.router)
    return app
