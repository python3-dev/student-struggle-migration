# src/app/modules/webhooks/router.py

from typing import Sequence
from uuid import UUID

import uuid6
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select

from src.app.core.deps import SessionDep, get_current_superuser
from src.app.modules.webhooks.models import WebhookEndpoint
from src.app.modules.webhooks.schemas import (
    WebhookCreate,
    WebhookPublic,
    WebhookSecret,
)

# Prefix is handled in api_router.py (/webhooks)
router = APIRouter(dependencies=[Depends(get_current_superuser)])


@router.post("", response_model=WebhookSecret)
async def create_webhook(
    webhook_in: WebhookCreate, session: SessionDep
) -> WebhookSecret:
    """
    Register a new webhook endpoint.
    Returns the secret only once upon creation.
    """
    # Generate secret if not provided
    secret = webhook_in.secret or uuid6.uuid7().hex

    webhook = WebhookEndpoint(
        url=str(webhook_in.url),
        description=webhook_in.description,
        events=webhook_in.events,
        is_active=webhook_in.is_active,
        secret=secret,
    )
    session.add(webhook)
    await session.commit()
    await session.refresh(webhook)

    return WebhookSecret(id=webhook.id, secret=webhook.secret)


@router.get("", response_model=list[WebhookPublic])
async def list_webhooks(session: SessionDep) -> Sequence[WebhookEndpoint]:
    """List all registered webhooks."""
    stmt = select(WebhookEndpoint).order_by(WebhookEndpoint.created_at.desc())
    result = await session.execute(stmt)
    return result.scalars().all()


@router.delete("/{webhook_id}")
async def delete_webhook(webhook_id: UUID, session: SessionDep) -> dict[str, bool]:
    """Unregister a webhook."""
    webhook = await session.get(WebhookEndpoint, webhook_id)
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")

    await session.delete(webhook)
    await session.commit()
    return {"ok": True}
