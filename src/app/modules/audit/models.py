from datetime import datetime
from typing import Optional
from uuid import UUID

import uuid6
from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func
from sqlmodel import Field, SQLModel


class AuditLog(SQLModel, table=True):
    """
    Immutable ledger of all database changes.

    Attributes
    ----------
    id : UUID
        Unique v7 identifier.
    actor_id : Optional[UUID]
        The User who performed the action. None implies System/Anonymous.
    action : str
        CREATE, UPDATE, or DELETE.
    table_name : str
        The database table affected.
    resource_id : UUID
        The primary key of the modified row.
    changes : dict
        A dictionary containing 'old' and 'new' values for updated fields.
    created_at : datetime
        Timestamp of the event.
    """

    id: UUID = Field(default_factory=uuid6.uuid7, primary_key=True, index=True)
    actor_id: Optional[UUID] = Field(default=None, index=True)
    action: str = Field(index=True, max_length=10)
    table_name: str = Field(index=True, max_length=50)
    resource_id: UUID = Field(index=True)
    changes: dict = Field(default_factory=dict, sa_column=Column(JSONB))
    created_at: datetime = Field(
        default_factory=datetime.now, sa_column_kwargs={"server_default": func.now()}
    )
