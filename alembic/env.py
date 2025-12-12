# ruff: noqa
# fmt: off
# flake8: noqa


import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config
from sqlmodel import SQLModel

from alembic import context
from src.app.core.config import settings
from src.app.core.db import naming_convention

# --- REGISTER MODELS FOR ALEMBIC ---
# Strict ordering: Independent -> Dependencies -> Dependents
from src.app.modules.auth.models import User  # noqa
from src.app.modules.media.models import Media  # noqa
from src.app.modules.webhooks.models import WebhookEndpoint  # noqa
from src.app.modules.authors.models import Author  # noqa
from src.app.modules.links import PostAuthorLink, PostTermLink  # noqa
from src.app.modules.taxonomy.models import Term  # noqa
from src.app.modules.posts.models import Post, PostRevision  # noqa
from src.app.modules.audit.models import AuditLog  # noqa

# Config setup
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", str(settings.SQLALCHEMY_DATABASE_URI))

target_metadata = SQLModel.metadata
target_metadata.naming_convention = naming_convention


def run_migrations_offline() -> None:
    """
    Run migrations in 'offline' mode.
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """
    Run migrations in 'online' mode.
    """
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
