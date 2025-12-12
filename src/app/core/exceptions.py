from typing import Any

from fastapi import Request
from fastapi.responses import ORJSONResponse


async def problem_exception_handler(request: Request, exc: Exception) -> ORJSONResponse:
    """
    Global exception handler implementing RFC 9457 Problem Details.

    Converts standard Python/FastAPI exceptions into 'application/problem+json' responses.
    This ensures consistent error parsing for frontend clients.

    Parameters
    ----------
    request : Request
        The incoming HTTP request.
    exc : Exception
        The raised exception (HTTPException or validation error).

    Returns
    -------
    ORJSONResponse
        A response with Content-Type: application/problem+json.
    """
    status_code = 500
    title = "Internal Server Error"
    detail = str(exc)
    instance = str(request.url.path)
    extensions: dict[str, Any] = {}

    if hasattr(exc, "status_code"):
        status_code = exc.status_code
        title = getattr(exc, "detail", "Error")
        if not isinstance(title, str):
            extensions["errors"] = title
            title = "Validation Error"
            detail = "The request parameters failed validation."
        else:
            detail = title

    # Standard RFC 9457 fields
    content = {
        "type": "about:blank",
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": instance,
    }

    content.update(extensions)

    return ORJSONResponse(
        status_code=status_code,
        content=content,
        media_type="application/problem+json",
    )
