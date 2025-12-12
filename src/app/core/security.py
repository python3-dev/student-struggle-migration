from datetime import datetime, timedelta, timezone
from typing import Any, Tuple
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from src.app.core.config import settings

ph = PasswordHasher(
    time_cost=4,
    memory_cost=65536,
    parallelism=1,
    hash_len=32,
    salt_len=16,
)

ALGORITHM = "HS256"


def create_access_token(
    subject: str | Any,
    expires_delta: timedelta | None = None,
    **kwargs: Any,
) -> str:
    """
    Generate a standard JWT Access Token with strict expiration.
    Accepts additional claims (e.g. role) via kwargs.

    Parameters
    ----------
    subject : str | Any
        The subject identifier (usually User ID).
    expires_delta : timedelta | None
        Optional custom expiration time.
    **kwargs : Any
        Additional claims to include in the token payload.

    Returns
    -------
    str
        Encoded JWT string.
    """
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )

    to_encode = {"exp": expire, "sub": str(subject), "scope": "access"}
    to_encode.update(kwargs)

    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)


def create_pre_auth_token(subject: str | Any) -> str:
    """
    Generate a short-lived token strictly for 2FA verification.
    """
    expire = datetime.now(timezone.utc) + timedelta(minutes=5)
    to_encode = {"exp": expire, "sub": str(subject), "scope": "pre_auth"}
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)


def create_preview_token(post_id: UUID) -> str:
    """
    Generate a signed token to view a specific post regardless of status.
    """
    expire = datetime.now(timezone.utc) + timedelta(hours=2)
    to_encode = {
        "exp": expire,
        "sub": str(post_id),
        "scope": "preview",
        "type": "content_preview",
    }
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)


def verify_preview_token(token: str, post_id: UUID) -> bool:
    """
    Verify if a preview token is valid for a specific post.
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("scope") != "preview":
            return False
        if payload.get("sub") != str(post_id):
            return False
        return True
    except Exception:
        return False


def verify_password(plain_password: str, hashed_password: str) -> Tuple[bool, bool]:
    """
    Verify a password against a hash using Argon2.
    """
    try:
        ph.verify(hashed_password, plain_password)

        if ph.check_needs_rehash(hashed_password):
            return True, True

        return True, False

    except (VerifyMismatchError, Exception):
        return False, False


def get_password_hash(password: str) -> str:
    """
    Generate a secure Argon2id hash.
    """
    return ph.hash(password)
