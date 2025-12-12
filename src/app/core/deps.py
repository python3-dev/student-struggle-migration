from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from src.app.core import security
from src.app.core.config import settings
from src.app.core.context import set_request_user_id
from src.app.core.db import get_db
from src.app.modules.auth.models import User, UserRole

reusable_oauth2 = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/auth/login")

SessionDep = Annotated[AsyncSession, Depends(get_db)]
TokenDep = Annotated[str, Depends(reusable_oauth2)]


async def get_current_user(session: SessionDep, token: TokenDep) -> User:
    """
    Validate JWT, fetch user, and establish security context.

    Parameters
    ----------
    session : SessionDep
        Database session.
    token : TokenDep
        JWT Access Token.

    Returns
    -------
    User
        The authenticated user model.

    Raises
    ------
    HTTPException
        If credentials are invalid or user is inactive.
    """
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = payload.get("sub")
    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )

    result = await session.execute(select(User).where(User.id == token_data))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")

    set_request_user_id(user.id)

    await session.execute(
        text("SELECT set_config('app.current_user_id', :uid, false)"),
        {"uid": str(user.id)},
    )
    await session.execute(
        text("SELECT set_config('app.current_user_role', :role, false)"),
        {"role": user.role.value},
    )

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_current_editor(current_user: CurrentUser) -> User:
    """
    Enforce Editor privileges.

    Parameters
    ----------
    current_user : CurrentUser
        The authenticated user.

    Returns
    -------
    User
        The user if authorized.

    Raises
    ------
    HTTPException
        If the user lacks editor privileges.
    """
    if current_user.role not in [UserRole.EDITOR, UserRole.SUPERUSER]:
        raise HTTPException(
            status_code=403, detail="Not enough privileges. Editor access required."
        )
    return current_user


async def get_current_superuser(current_user: CurrentUser) -> User:
    """
    Enforce Superuser privileges.

    Parameters
    ----------
    current_user : CurrentUser
        The authenticated user.

    Returns
    -------
    User
        The user if authorized.

    Raises
    ------
    HTTPException
        If the user lacks superuser privileges.
    """
    if current_user.role != UserRole.SUPERUSER:
        raise HTTPException(
            status_code=403, detail="Not enough privileges. Superuser access required."
        )
    return current_user
