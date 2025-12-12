# ruff: noqa
# fmt: off
# flake8: noqa
# mypy: ignore-errors

import os

# 1. Set Test Environment (SOTA: Must be before app imports to disable Audit Logs)
os.environ["ENVIRONMENT"] = "test"

import asyncio
import orjson
from typing import AsyncGenerator, Any

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import PostgresDsn
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool
from sqlmodel import SQLModel, text

from src.app.core.config import settings
from src.app.core.db import get_db, orjson_serializer, orjson_deserializer
from src.app.core.security import create_access_token, get_password_hash
from src.app.main import app

# Import ALL models to ensure metadata registration
from src.app.modules.auth.models import User, UserRole
from src.app.modules.authors.models import Author
from src.app.modules.media.models import Media
from src.app.modules.posts.models import Post, PostRevision
from src.app.modules.taxonomy.models import Term
from src.app.modules.links import PostAuthorLink, PostTermLink
from src.app.modules.webhooks.models import WebhookEndpoint
from src.app.modules.audit.models import AuditLog
from src.app.core.limiter import limiter


limiter.enabled = False

# 2. Configure Test Database
TEST_DB_NAME = "cms_test"

# Capture the original Admin URL (using default DB) before we modify settings
ADMIN_DB_URL = str(settings.SQLALCHEMY_DATABASE_URI)

# SOTA Fix: Modify the source field, not the computed property.
# The app will now "see" the test DB URI when accessing settings.SQLALCHEMY_DATABASE_URI
settings.POSTGRES_DB = TEST_DB_NAME
TEST_DB_URL = str(settings.SQLALCHEMY_DATABASE_URI)


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session", autouse=True)
async def create_test_database() -> AsyncGenerator[None, None]:
    """
    Connect to default DB to create/drop the test DB.
    Auto-runs once per session.
    """
    admin_engine = create_async_engine(
        ADMIN_DB_URL, isolation_level="AUTOCOMMIT", echo=False
    )
    async with admin_engine.connect() as conn:
        # FORCE DROP to clear any broken state from previous runs
        await conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB_NAME} WITH (FORCE)"))
        await conn.execute(text(f"CREATE DATABASE {TEST_DB_NAME}"))

    await admin_engine.dispose()
    yield


@pytest.fixture(scope="session")
async def db_engine(create_test_database: None) -> AsyncGenerator[Any, None]:
    """
    Global Engine Fixture.
    Creates the engine once per test session.
    """
    engine = create_async_engine(
        TEST_DB_URL, 
        future=True, 
        echo=False, 
        poolclass=NullPool,
        json_serializer=orjson_serializer,
        json_deserializer=orjson_deserializer
    )

    async with engine.begin() as conn:
        # 1. Clean Slate
        await conn.run_sync(SQLModel.metadata.drop_all)
        
        # 2. Drop Enums manually to prevent conflicts
        await conn.execute(text("DROP TYPE IF EXISTS userrole CASCADE"))
        
        # 3. Setup Extensions
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        
        # 4. Create Tables
        await conn.run_sync(SQLModel.metadata.create_all)

        # 5. Enable RLS (SOTA: Replicate production security in tests)
        await conn.execute(text("ALTER TABLE post ENABLE ROW LEVEL SECURITY"))
        
        # Policy 1: Public Read
        await conn.execute(text("""
            CREATE POLICY post_read_policy ON post
            FOR SELECT
            USING (status = 'publish' OR current_setting('app.current_user_id', true) IS NOT NULL)
        """))

        # Policy 2: Editor Write
        await conn.execute(text("""
            CREATE POLICY post_write_policy ON post
            FOR UPDATE
            USING (
                current_setting('app.current_user_id', true) IS NOT NULL 
                AND
                EXISTS (
                    SELECT 1 FROM postauthorlink pal
                    JOIN author a ON pal.author_id = a.id
                    WHERE pal.post_id = post.id
                    AND a.user_id::text = current_setting('app.current_user_id', true)
                )
            )
        """))

    yield engine
    await engine.dispose()


@pytest.fixture(scope="function")
async def session(db_engine: Any) -> AsyncGenerator[AsyncSession, None]:
    """
    Transactional Session Fixture.
    Wraps every test in a transaction that is ROLLED BACK at the end.
    """
    connection = await db_engine.connect()
    transaction = await connection.begin()

    session_factory = sessionmaker(
        bind=connection,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        # SOTA: Allows app code to call commit() without closing the test transaction
        join_transaction_mode="create_savepoint",
    )

    async with session_factory() as session:
        yield session

    await transaction.rollback()
    await connection.close()


@pytest.fixture(scope="function")
async def client(session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """
    FastAPI Client with Database Dependency Overridden.
    """
    async def get_session_override() -> AsyncGenerator[AsyncSession, None]:
        # SOTA: Mock the RLS Context Injection
        from src.app.core.context import get_request_user_id
        user_id = get_request_user_id()
        if user_id:
             await session.execute(
                text("SELECT set_config('app.current_user_id', :uid, true)"),
                {"uid": str(user_id)},
            )
        yield session

    app.dependency_overrides[get_db] = get_session_override

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c

    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
async def superuser(session: AsyncSession) -> User:
    user = User(
        user_email="admin@example.com",
        user_login="admin",
        display_name="Admin",
        hashed_password=get_password_hash("password"),
        role=UserRole.SUPERUSER,
        user_nicename="admin-nick",
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@pytest.fixture(scope="function")
def superuser_token_headers(superuser: User) -> dict[str, str]:
    access_token = create_access_token(subject=str(superuser.id))
    return {"Authorization": f"Bearer {access_token}"}


@pytest.fixture(scope="function")
async def editor_user(session: AsyncSession) -> User:
    user = User(
        user_email="editor@example.com",
        user_login="editor",
        display_name="Editor",
        hashed_password=get_password_hash("password"),
        role=UserRole.EDITOR,
        user_nicename="editor-nick",
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@pytest.fixture(scope="function")
def editor_token_headers(editor_user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(editor_user.id))}"}
