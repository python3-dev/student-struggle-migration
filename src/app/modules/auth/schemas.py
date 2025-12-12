from typing import Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr

from src.app.modules.auth.models import UserRole


class Token(BaseModel):
    """
    Standard OAuth2 Access Token.
    """

    access_token: str
    token_type: str = "bearer"


class PreAuthToken(BaseModel):
    """
    Intermediate token returned when 2FA is required.
    Cannot be used to access protected resources.
    """

    temp_token: str
    action: Literal["2fa_required"] = "2fa_required"


# Union allows the login endpoint to return either a full token or a 2FA challenge
LoginResponse = Union[Token, PreAuthToken]


class UserPublic(BaseModel):
    """
    Public user profile DTO.
    """

    id: UUID
    user_email: EmailStr
    user_login: str
    display_name: str | None = None
    is_active: bool
    role: UserRole
    totp_enabled: bool

    model_config = ConfigDict(from_attributes=True)


class UserCreate(BaseModel):
    """
    Payload for user creation.
    """

    user_email: EmailStr
    password: str
    user_login: str
    display_name: str


class TOTPSetupResponse(BaseModel):
    """
    Response containing the secret and QR code for authenticator apps.
    """

    secret: str
    qr_code: str  # Base64 encoded PNG


class TOTPVerify(BaseModel):
    """
    Payload to verify and enable 2FA.
    """

    code: str
