"""Meta WhatsApp webhook endpoints.

GET  /webhook/whatsapp  - one-time callback URL verification by Meta
POST /webhook/whatsapp  - incoming events (messages, statuses, ...)
"""

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse
from pydantic import ValidationError

from app.config import Settings
from app.dependencies import get_app_settings, get_webhook_service
from app.models.webhook import WHATSAPP_OBJECT, WebhookPayload
from app.services.webhook_service import WebhookService
from app.utils.security import verify_signature, verify_token_matches

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhook", tags=["webhook"])

SIGNATURE_HEADER = "X-Hub-Signature-256"
MAX_BODY_BYTES = 1_000_000  # Meta payloads are a few KB; refuse anything absurd


@router.get(
    "/whatsapp",
    response_class=PlainTextResponse,
    summary="Meta webhook verification",
    responses={403: {"description": "Verification failed"}},
)
async def verify_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
    settings: Settings = Depends(get_app_settings),
) -> PlainTextResponse:
    if (
        hub_mode == "subscribe"
        and hub_challenge is not None
        and verify_token_matches(settings.whatsapp_verify_token.get_secret_value(), hub_verify_token)
    ):
        logger.info("webhook_verified")
        return PlainTextResponse(content=hub_challenge, status_code=status.HTTP_200_OK)

    logger.warning("webhook_verification_failed", extra={"hub_mode": hub_mode})
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verification failed")


@router.post(
    "/whatsapp",
    summary="Receive WhatsApp webhook events",
    responses={
        403: {"description": "Missing or invalid X-Hub-Signature-256"},
        413: {"description": "Payload too large"},
        500: {"description": "Temporary failure; Meta will redeliver"},
    },
)
async def receive_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_app_settings),
    service: WebhookService = Depends(get_webhook_service),
) -> dict[str, str]:
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_BODY_BYTES:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE)

    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE)

    # 1. Authenticate: the signature must be checked against the raw bytes.
    if not verify_signature(
        settings.whatsapp_app_secret.get_secret_value(),
        body,
        request.headers.get(SIGNATURE_HEADER),
    ):
        logger.warning(
            "webhook_signature_invalid",
            extra={"has_signature": SIGNATURE_HEADER.lower() in request.headers},
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid signature")

    # 2. Validate structure. The payload is genuinely from Meta, so retrying
    #    would not fix a parse problem: acknowledge with 200 and log it.
    try:
        payload = WebhookPayload.model_validate_json(body)
    except ValidationError as exc:
        logger.warning(
            "webhook_payload_invalid",
            extra={"error_count": exc.error_count(), "body_bytes": len(body)},
        )
        return {"status": "ignored"}

    if payload.object != WHATSAPP_OBJECT:
        logger.info("webhook_object_ignored", extra={"object": payload.object})
        return {"status": "ignored"}

    # 3. Dedupe + record. A database error here propagates as a 500 so Meta retries.
    messages = service.extract_inbound_messages(payload)
    new_messages = await service.claim_new_messages(messages)

    # 4. Reply etc. after the 200 has gone back to Meta.
    if new_messages:
        background_tasks.add_task(service.process_messages, new_messages)

    logger.info(
        "webhook_received",
        extra={"messages": len(messages), "new_messages": len(new_messages)},
    )
    return {"status": "received"}
