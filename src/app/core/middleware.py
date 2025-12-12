from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp


class EdgeCacheMiddleware(BaseHTTPMiddleware):
    """
    Middleware to inject Cache-Control headers for Edge CDNs.

    Applies 'stale-while-revalidate' strategies to public GET endpoints,
    ensuring high availability and low latency.
    """

    def __init__(
        self, app: ASGIApp, max_age: int = 60, stale_while_revalidate: int = 600
    ) -> None:
        super().__init__(app)
        self.max_age: int = max_age
        self.stale_while_revalidate = stale_while_revalidate

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        """
        Intercept request and modify response headers.
        """
        response: Response = await call_next(request)

        # Apply caching only to successful public GET requests
        if (
            request.method == "GET"
            and response.status_code == 200
            and not request.url.path.startswith("/api/v1/admin")
            and not request.url.path.startswith("/api/v1/auth")
        ):
            # public: cacheable by shared caches (CDNs)
            # max-age: freshness duration in seconds
            # stale-while-revalidate: grace period to serve stale content while updating
            cache_control = (
                f"public, max-age={self.max_age}, "
                f"stale-while-revalidate={self.stale_while_revalidate}"
            )
            response.headers["Cache-Control"] = cache_control

        return response
