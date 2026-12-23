"""FastAPI dependencies.

Long-lived objects (settings, Supabase client, HTTP client, services) are
created once in `app.main` and stored on `app.state`. Routes reach them
through these functions, which tests can override.
"""

from fastapi import Request

from app.config import Settings
from app.services.webhook_service import WebhookService


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_webhook_service(request: Request) -> WebhookService:
    return request.app.state.webhook_service
