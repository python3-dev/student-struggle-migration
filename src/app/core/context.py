from contextvars import ContextVar
from typing import Optional
from uuid import UUID

_request_user_id: ContextVar[Optional[UUID]] = ContextVar(
    "request_user_id", default=None
)
_request_user_role: ContextVar[Optional[str]] = ContextVar(
    "request_user_role", default=None
)


def set_request_user_id(user_id: UUID) -> None:
    """
    Set the User ID for the current request context.

    Parameters
    ----------
    user_id : UUID
        The ID of the authenticated user.
    """
    _request_user_id.set(user_id)


def set_request_user_context(user_id: UUID, role: str) -> None:
    """
    Set the User ID and Role for the current request context.

    Parameters
    ----------
    user_id : UUID
        The ID of the authenticated user.
    role : str
        The role of the user (e.g., 'superuser', 'editor').
    """
    _request_user_id.set(user_id)
    _request_user_role.set(role)


def get_request_user_id() -> Optional[UUID]:
    """
    Retrieve the User ID for the current request context.

    Returns
    -------
    Optional[UUID]
        The ID of the user.
    """
    return _request_user_id.get()


def get_request_user_role() -> Optional[str]:
    """
    Retrieve the User Role for the current request context.

    Returns
    -------
    Optional[str]
        The role of the user.
    """
    return _request_user_role.get()
