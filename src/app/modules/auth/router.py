import base64
import io
from datetime import timedelta
from typing import Annotated

import jwt
import pyotp
import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlmodel import select

from src.app.core import security
from src.app.core.config import settings
from src.app.core.deps import CurrentUser, SessionDep
from src.app.core.limiter import limiter
from src.app.modules.auth.models import User
from src.app.modules.auth.schemas import (
    LoginResponse,
    PreAuthToken,
    Token,
    TOTPSetupResponse,
    TOTPVerify,
    UserPublic,
)

router = APIRouter()


@router.post("/login", response_model=LoginResponse)
@limiter.limit("5/minute")
async def login_access_token(
    request: Request,
    session: SessionDep,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> LoginResponse:
    """
    OAuth2 compatible token login.
    Handles standard login and 2FA challenges.

    Returns
    -------
    LoginResponse
        Either a valid Access Token or a Pre-Auth Token if 2FA is required.
    """
    statement = select(User).where(User.user_email == form_data.username)
    result = await session.execute(statement)
    user = result.scalars().first()

    if not user:
        raise HTTPException(status_code=400, detail="Incorrect email or password")

    is_valid, needs_rehash = security.verify_password(
        form_data.password, user.hashed_password
    )

    if not is_valid:
        raise HTTPException(status_code=400, detail="Incorrect email or password")

    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")

    if needs_rehash:
        user.hashed_password = security.get_password_hash(form_data.password)
        session.add(user)
        await session.commit()

    if user.totp_enabled:
        return PreAuthToken(
            temp_token=security.create_pre_auth_token(user.id),
            action="2fa_required",
        )

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return Token(
        access_token=security.create_access_token(
            user.id, role=user.role, expires_delta=access_token_expires
        )
    )


@router.post("/login/totp", response_model=Token)
@limiter.limit("5/minute")
async def finalize_login_totp(
    request: Request,
    session: SessionDep,
    payload: TOTPVerify,
    temp_token: str,
) -> Token:
    """
    Finalize login by verifying TOTP code.

    Parameters
    ----------
    payload : TOTPVerify
        Contains the 6-digit code.
    temp_token : str
        The pre-auth token received from /login.
    """
    try:
        decoded = jwt.decode(
            temp_token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        if decoded.get("scope") != "pre_auth":
            raise HTTPException(status_code=403, detail="Invalid token scope")
        user_id = decoded.get("sub")
    except Exception:
        raise HTTPException(status_code=403, detail="Invalid or expired session")

    db_user = await session.get(User, user_id)
    if not db_user or not db_user.totp_secret:
        raise HTTPException(status_code=400, detail="User configuration error")

    totp = pyotp.TOTP(db_user.totp_secret)
    if not totp.verify(payload.code, valid_window=1):
        raise HTTPException(status_code=400, detail="Invalid code")

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return Token(
        access_token=security.create_access_token(
            db_user.id, role=db_user.role, expires_delta=access_token_expires
        )
    )


@router.post("/totp/setup", response_model=TOTPSetupResponse)
async def setup_totp(
    current_user: CurrentUser,
    session: SessionDep,
) -> TOTPSetupResponse:
    """
    Generate a TOTP secret and QR code for the current user.
    Does NOT enable 2FA until verified.
    """
    # Generate random base32 secret
    secret = pyotp.random_base32()

    # Generate Provisioning URI (for QR Code)
    uri = pyotp.totp.TOTP(secret).provisioning_uri(
        name=current_user.user_email, issuer_name=settings.PROJECT_NAME
    )

    # Generate QR Code Image
    img = qrcode.make(uri)
    buffered = io.BytesIO()
    img.save(buffered, "PNG")
    img_str: str = base64.b64encode(buffered.getvalue()).decode("utf-8")

    # Store secret temporarily (or overwrite existing)
    # Ideally, we should store this in a temporary Redis key until verified,
    # but storing in DB with totp_enabled=False is acceptable for MVP.
    current_user.totp_secret = secret
    current_user.totp_enabled = False  # Ensure it's not active yet
    session.add(current_user)
    await session.commit()

    return TOTPSetupResponse(secret=secret, qr_code=img_str)


@router.post("/totp/enable", response_model=UserPublic)
async def enable_totp(
    current_user: CurrentUser,
    session: SessionDep,
    payload: TOTPVerify,
) -> User:
    """
    Verify the code generated from the setup step and enable 2FA.
    """
    if not current_user.totp_secret:
        raise HTTPException(status_code=400, detail="TOTP not setup")

    totp = pyotp.TOTP(current_user.totp_secret)
    if not totp.verify(payload.code, valid_window=1):
        raise HTTPException(status_code=400, detail="Invalid code")

    current_user.totp_enabled = True
    session.add(current_user)
    await session.commit()
    await session.refresh(current_user)

    return current_user


@router.post("/totp/disable", response_model=UserPublic)
async def disable_totp(
    current_user: CurrentUser,
    session: SessionDep,
) -> User:
    """
    Disable 2FA for the current user.
    """
    current_user.totp_enabled = False
    current_user.totp_secret = None
    session.add(current_user)
    await session.commit()
    await session.refresh(current_user)

    return current_user


@router.get("/me", response_model=UserPublic)
async def read_users_me(current_user: CurrentUser) -> User:
    """
    Fetch the current logged-in user.
    """
    return current_user
