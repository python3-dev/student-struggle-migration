from datetime import datetime, timezone
from uuid import UUID

import uuid6
from sqlalchemy.sql import func
from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    """Return current time in UTC with timezone info."""
    return datetime.now(timezone.utc)


class UUIDModel(SQLModel):
    """
    Abstract Base Class for models using UUIDv7 Primary Keys.

    Why UUIDv7?
    1. Time-sortable: B-Tree index performance is similar to Integers (High Efficiency).
    2. Collision-resistant: Safe for distributed systems.
    3. Postgres 18 ready: Native support for UUIDv7 optimizations.
    """

    id: UUID = Field(
        default_factory=uuid6.uuid7,
        primary_key=True,
        index=True,
        nullable=False,
        description="UUIDv7 Primary Key",
    )


class TimestampModel(SQLModel):
    created_at: datetime = Field(
        default_factory=datetime.now, sa_column_kwargs={"server_default": func.now()}
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column_kwargs={"server_default": func.now(), "onupdate": func.now()},
    )
