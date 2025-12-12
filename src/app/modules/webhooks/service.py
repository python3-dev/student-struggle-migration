"""src/app/modules/webhooks/service.py"""

import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Sequence

import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from src.app.modules.webhooks.models import WebhookEndpoint

logger = logging.getLogger(__name__)


def generate_signature(secret: str, payload: bytes) -> str:
    """
    Generate HMAC-SHA256 signature for the payload.

    Parameters
    ----------
    secret : str
        The shared secret key.
    payload : bytes
        The raw JSON byte string of the request body.

    Returns
    -------
    str
        The hexadecimal digest of the signature.
    """
    return hmac.new(
        key=secret.encode(), msg=payload, digestmod=hashlib.sha256
    ).hexdigest()


async def trigger_webhook(
    url: str, secret: str, event: str, data: Dict[str, Any]
) -> None:
    """
    Send a signed POST request to the webhook URL.

    This function is designed to be run as a BackgroundTask. It handles
    serialization, signing, and error logging.

    Parameters
    ----------
    url : str
        The destination URL.
    secret : str
        The shared secret for signing.
    event : str
        The name of the event triggering this webhook.
    data : Dict[str, Any]
        The payload data.
    """
    payload_dict = {
        "event": event,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }
    payload_bytes = json.dumps(payload_dict).encode()
    signature = generate_signature(secret, payload_bytes)

    headers = {
        "Content-Type": "application/json",
        "X-Hub-Signature-256": f"sha256={signature}",
        "User-Agent": "CMS-Webhook-Bot/1.0",
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.post(url, content=payload_bytes, headers=headers)
            response.raise_for_status()
            logger.info(f"Webhook {event} sent to {url}: {response.status_code}")
        except Exception as e:
            logger.error(f"Failed to send webhook {event} to {url}: {e}")


async def get_subscribers(
    session: AsyncSession, event: str
) -> Sequence[WebhookEndpoint]:
    """
    Fetch all active webhooks subscribed to a specific event.

    Parameters
    ----------
    session : AsyncSession
        The database session.
    event : str
        The event name to filter by.

    Returns
    -------
    Sequence[WebhookEndpoint]
        A list of active webhook endpoints matching the event.
    """
    stmt = select(WebhookEndpoint).where(
        WebhookEndpoint.is_active,
        WebhookEndpoint.events.contains([event]),  # type: ignore
    )
    result = await session.execute(stmt)
    return result.scalars().all()
