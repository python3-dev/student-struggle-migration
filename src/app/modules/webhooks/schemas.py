"""src/app/modules/webhooks/schemas.py"""

from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, HttpUrl


class WebhookBase(BaseModel):
    """
    Shared properties for Webhook operations.
    """

    url: HttpUrl
    description: Optional[str] = None
    events: List[str]
    is_active: bool = True


class WebhookCreate(WebhookBase):
    """
    Schema for creating a new webhook.

    Attributes
    ----------
    secret : Optional[str]
        Optional manual secret. If omitted, one will be generated.
    """

    secret: Optional[str] = None


class WebhookUpdate(BaseModel):
    """
    Schema for updating an existing webhook.
    """

    url: Optional[HttpUrl] = None
    description: Optional[str] = None
    events: Optional[List[str]] = None
    is_active: Optional[bool] = None


class WebhookPublic(WebhookBase):
    """
    Public representation of a webhook.
    Excludes the secret for security.
    """

    id: UUID
    model_config = ConfigDict(from_attributes=True)


class WebhookSecret(BaseModel):
    """
    Schema for revealing the webhook secret and ID upon creation.
    """

    id: UUID
    secret: str
