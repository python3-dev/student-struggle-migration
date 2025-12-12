import os  # Added
from typing import Any, AsyncGenerator
from uuid import UUID

import orjson
from sqlalchemy import MetaData, event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session
from sqlmodel import SQLModel

from src.app.core.audit import audit_listener
from src.app.core.config import settings
from src.app.core.context import get_request_user_id

naming_convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

SQLModel.metadata = MetaData(naming_convention=naming_convention)


def orjson_serializer(obj: Any) -> str:
    """
    Serialize objects to JSON using orjson.
    Handles UUIDs and Datetimes automatically via default fallback.
    """

    def default(o: Any) -> Any:
        if hasattr(o, "isoformat"):
            return o.isoformat()
        if hasattr(o, "__str__"):
            return str(o)
        raise TypeError(f"Type {type(o)} not serializable")

    return orjson.dumps(obj, default=default).decode("utf-8")


def orjson_deserializer(obj: str | bytes) -> Any:
    return orjson.loads(obj)


async_engine: AsyncEngine = create_async_engine(
    str(settings.SQLALCHEMY_DATABASE_URI),
    echo=settings.ENVIRONMENT == "local",
    future=True,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_recycle=settings.DB_POOL_RECYCLE,
    pool_pre_ping=True,
    json_serializer=orjson_serializer,
    json_deserializer=orjson_deserializer,
)

if os.getenv("ENVIRONMENT") != "test":
    event.listen(Session, "after_flush", audit_listener)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    autoflush=False,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            user_id: UUID | None = get_request_user_id()
            if user_id:
                await session.execute(
                    text("SELECT set_config('app.current_user_id', :uid, true)"),
                    {"uid": str(user_id)},
                )
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
