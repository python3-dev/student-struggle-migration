import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator
from uuid import UUID

import jwt
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from strawberry.fastapi import GraphQLRouter

from src.app.api_router import api_router
from src.app.core.config import settings
from src.app.core.context import set_request_user_id
from src.app.core.db import AsyncSessionLocal
from src.app.core.exceptions import problem_exception_handler
from src.app.core.limiter import limiter
from src.app.core.middleware import EdgeCacheMiddleware
from src.app.core.security import ALGORITHM
from src.app.graphql.schema import schema

# Configure Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Any) -> Response:
        auth_header: str | None = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token: str = auth_header.split(" ")[1]
            try:
                payload = jwt.decode(
                    token,
                    settings.SECRET_KEY,
                    algorithms=[ALGORITHM],
                    options={"verify_signature": False},
                )
                user_id = payload.get("sub")
                if user_id:
                    set_request_user_id(UUID(user_id))
            except Exception:
                pass

        response: Response = await call_next(request)
        return response


async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> Response:
    return _rate_limit_exceeded_handler(request, exc)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application Lifecycle Manager.

    1. Startup: Initializes DB connection pool and verifies connectivity.
    2. Shutdown: Gracefully closes connections.
    """
    logger.info("🚀 Starting CMS Backend...")

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        logger.info("✅ Database connection established (PostgreSQL 18.1/AsyncPG)")
    except Exception as e:
        logger.error(f"❌ Database connection failed: {e}")
        raise e

    yield
    logger.info("🛑 Shutting down CMS Backend...")


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    default_response_class=ORJSONResponse,
    lifespan=lifespan,
)

# SOTA: Register Problem Details Handler
app.add_exception_handler(StarletteHTTPException, problem_exception_handler)
app.add_exception_handler(RequestValidationError, problem_exception_handler)
app.add_exception_handler(Exception, problem_exception_handler)

graphql_app = GraphQLRouter(schema)
app.include_router(graphql_app, prefix="/graphql")

app.state.limiter = limiter

app.add_middleware(AuditMiddleware)
app.add_middleware(EdgeCacheMiddleware, max_age=60, stale_while_revalidate=600)

app.include_router(api_router, prefix=settings.API_V1_STR)

app.add_exception_handler(RateLimitExceeded, rate_limit_handler)

if settings.BACKEND_CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin) for origin in settings.BACKEND_CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.get("/health", tags=["System"])
async def health_check() -> dict[str, str]:
    """
    K8s/Docker Health Check Endpoint.
    """
    return {"status": "ok", "version": "0.1.0", "environment": settings.ENVIRONMENT}


@app.get("/")
async def root() -> dict[str, str]:
    """Root redirect to docs for developer convenience."""
    return {"message": "Welcome to the CMS Backend. Visit /docs for Swagger UI."}
