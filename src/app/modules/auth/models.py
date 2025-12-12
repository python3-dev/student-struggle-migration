from enum import Enum
from typing import Optional

from pydantic import EmailStr
from sqlmodel import Field, SQLModel

from src.app.core.base_model import TimestampModel, UUIDModel


class UserRole(str, Enum):
    """
    Enumeration of available user roles for RBAC.
    """

    SUPERUSER = "superuser"
    EDITOR = "editor"


class UserBase(SQLModel):
    """
    Base User properties visible to the application.
    """

    user_login: str = Field(unique=True, index=True, max_length=60)
    user_email: EmailStr = Field(unique=True, index=True, max_length=255)
    display_name: str = Field(max_length=250)
    user_nicename: str = Field(unique=True, index=True, max_length=50)
    is_active: bool = Field(default=True)
    role: UserRole = Field(default=UserRole.EDITOR)


class User(UserBase, UUIDModel, TimestampModel, table=True):
    """
    Database User Model.

    Attributes
    ----------
    hashed_password : str
        The argon2id hashed password.
    totp_secret : Optional[str]
        Base32 encoded secret for Time-based One-Time Passwords.
        If None, 2FA is not set up.
    totp_enabled : bool
        Flag to enforce 2FA check during login.
    """

    hashed_password: str = Field(nullable=False)
    totp_secret: Optional[str] = Field(default=None, max_length=32)
    totp_enabled: bool = Field(default=False)
