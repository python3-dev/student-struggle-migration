"""src/app/modules/webhooks/models.py"""

from typing import List, Optional

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from src.app.core.base_model import TimestampModel, UUIDModel


class WebhookEndpoint(UUIDModel, TimestampModel, table=True):
    """
    Registry of external URLs to notify when events occur.

    Attributes
    ----------
    url : str
        The destination URL.
    description : Optional[str]
        Human-readable name or description of the webhook integration.
    secret : str
        Shared secret key used to sign the payload (HMAC-SHA256).
    events : List[str]
        List of event names this endpoint subscribes to.
    is_active : bool
        Whether this webhook is currently enabled.
    """

    url: str = Field(index=True, max_length=2048)
    description: Optional[str] = Field(default=None, max_length=500)
    secret: str = Field(max_length=255)
    events: List[str] = Field(default_factory=list, sa_column=Column(JSONB))
    is_active: bool = Field(default=True)
