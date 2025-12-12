# ruff: noqa
# fmt: off
# flake8: noqa


import sys
import traceback
from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

import uuid6
from sqlalchemy import MetaData, create_engine
from sqlmodel import Field, Session, SQLModel, select

from src.app.core.config import settings

# ==============================================================================
# 1. IMPORTS (STRICT ORDER FIXED)
# ==============================================================================

# 1. Base/Independent Models
from src.app.modules.auth.models import User as NewUser, UserRole  # noqa
from src.app.modules.media.models import Media as NewMedia   # noqa
from src.app.modules.links import PostAuthorLink, PostTermLink   # noqa

# 2. Dependencies (Author, Term)
# These MUST be imported before Post so the registry sees them
from src.app.modules.authors.models import Author as NewAuthor   # noqa
from src.app.modules.taxonomy.models import Term as NewTerm  # noqa

# 3. Dependent Models (Post)
from src.app.modules.posts.models import Post as NewPost  # noqa

# ==============================================================================
# 2. ISOLATED LEGACY SCHEMA
# ==============================================================================

legacy_metadata = MetaData()


class OldBase(SQLModel):
    metadata = legacy_metadata


class OldUser(OldBase, table=True):
    __tablename__ = "user"
    id: int | None = Field(default=None, primary_key=True)
    user_login: str
    display_name: str
    user_nicename: str
    user_email: str


class OldMedia(OldBase, table=True):
    __tablename__ = "media"
    id: int | None = Field(default=None, primary_key=True)
    source_url: str
    local_path: str
    mime_type: str | None
    file_hash: str
    alt_text: str | None


class OldPost(OldBase, table=True):
    __tablename__ = "post"
    id: int | None = Field(default=None, primary_key=True)
    guid: str
    title: str
    slug: str
    permalink: str
    content: str
    excerpt: str | None
    author_id: int
    featured_media_id: int | None
    parent_id: int | None
    status: str
    post_type: str
    published_at: datetime | None = Field(default=None)
    published_gmt: datetime | None = Field(default=None)
    modified_at: datetime | None = Field(default=None)
    menu_order: int


# ==============================================================================
# 3. CONFIGURATION
# ==============================================================================

SQLITE_URL = "sqlite:///backup.sqlite"
POSTGRES_SYNC_URL = str(settings.SQLALCHEMY_DATABASE_URI).replace(
    "+asyncpg", "+psycopg2"
)

source_engine = create_engine(SQLITE_URL)
dest_engine = create_engine(POSTGRES_SYNC_URL)

ID_MAP: Dict[str, Dict[int, UUID]] = {
    "users": {},
    "authors": {},
    "media": {},
    "posts": {},
}


# ==============================================================================
# 4. MIGRATION LOGIC
# ==============================================================================


def generate_map(source_session: Session, model: Any, map_key: str) -> None:
    print(f"  └── Mapping IDs for {map_key}...")
    items = source_session.exec(select(model)).all()
    for item in items:
        if item.id is not None:
            ID_MAP[map_key][item.id] = uuid6.uuid7()


def migrate_identities(source: Session, dest: Session) -> None:
    print("🚀 Migrating Identities (Users + Authors)...")
    generate_map(source, OldUser, "users")
    generate_map(source, OldUser, "authors")

    users = source.exec(select(OldUser)).all()
    for old in users:
        if old.id is None:
            continue

        new_user_id = ID_MAP["users"][old.id]
        new_author_id = ID_MAP["authors"][old.id]

        new_user = NewUser(
            id=new_user_id,
            user_login=old.user_login,
            user_email=old.user_email,
            display_name=old.display_name,
            user_nicename=old.user_nicename,
            hashed_password="$argon2id$v=19$m=65536,t=3,p=4$PLACEHOLDER$RESET_REQUIRED",
            is_active=True,
            role=UserRole.SUPERUSER if old.id == 1 else UserRole.EDITOR,
        )
        dest.add(new_user)

        new_author = NewAuthor(
            id=new_author_id,
            name=old.display_name,
            slug=old.user_nicename,
            email=old.user_email,
            bio=f"Author profile for {old.display_name}",
            user_id=new_user_id,
        )
        dest.add(new_author)

    print(f"  ✅ Staged {len(users)} users and authors.")


def migrate_media(source: Session, dest: Session) -> None:
    print("🚀 Migrating Media...")
    generate_map(source, OldMedia, "media")

    medias = source.exec(select(OldMedia)).all()
    for old in medias:
        if old.id is None:
            continue

        new_id = ID_MAP["media"][old.id]
        new_obj = NewMedia(
            id=new_id,
            source_url=old.source_url,
            local_path=old.local_path,
            mime_type=old.mime_type,
            file_hash=old.file_hash,
            alt_text=old.alt_text,
        )
        dest.add(new_obj)
    print(f"  ✅ Staged {len(medias)} media items.")


def migrate_posts(source: Session, dest: Session) -> None:
    print("🚀 Migrating Posts...")
    generate_map(source, OldPost, "posts")

    posts = source.exec(select(OldPost)).all()
    skipped_orphans = 0

    for old in posts:
        if old.id is None:
            continue

        new_id = ID_MAP["posts"][old.id]
        new_author_id = ID_MAP["authors"].get(old.author_id)

        if not new_author_id:
            skipped_orphans += 1
            continue

        new_media_id = None
        if old.featured_media_id:
            new_media_id = ID_MAP["media"].get(old.featured_media_id)

        new_parent_id = None
        if old.parent_id:
            new_parent_id = ID_MAP["posts"].get(old.parent_id)

        pub_at = old.published_at if old.published_at else datetime.now()
        pub_gmt = old.published_gmt if old.published_gmt else datetime.now()
        mod_at = old.modified_at if old.modified_at else datetime.now()

        # Simple string to JSONB block conversion
        content_block = {"type": "paragraph", "text": old.content}

        new_obj = NewPost(
            id=new_id,
            guid=old.guid,
            title=old.title,
            slug=old.slug,
            permalink=old.permalink,
            content=[content_block],
            excerpt=old.excerpt,
            status=old.status,
            post_type=old.post_type,
            menu_order=old.menu_order,
            published_at=pub_at,
            published_gmt=pub_gmt,
            modified_at=mod_at,
            language="en",
            featured_media_id=new_media_id,
            parent_id=new_parent_id,
        )
        dest.add(new_obj)
        dest.flush()

        link = PostAuthorLink(post_id=new_id, author_id=new_author_id)
        dest.add(link)

    print(f"  ✅ Staged {len(posts) - skipped_orphans} posts.")
    if skipped_orphans:
        print(f"  ⚠️ Skipped {skipped_orphans} orphan posts.")


def run_migration() -> None:
    print("---------------------------------------------------------")
    print("📦 Legacy Migration: SQLite (Int) -> Postgres (UUIDv7)")
    print("---------------------------------------------------------")

    with Session(source_engine) as source_sess, Session(dest_engine) as dest_sess:
        try:
            migrate_identities(source_sess, dest_sess)
            print("⏳ Flushing Identities...")
            dest_sess.flush()

            migrate_media(source_sess, dest_sess)
            print("⏳ Flushing Media...")
            dest_sess.flush()

            migrate_posts(source_sess, dest_sess)

            print("---------------------------------------------------------")
            print("⏳ Committing transaction to PostgreSQL...")
            dest_sess.commit()
            print("---------------------------------------------------------")
            print("🎉 MIGRATION SUCCESSFUL! Data is persistent.")

        except Exception as e:
            print(f"❌ Migration Failed: {e}")
            dest_sess.rollback()
            traceback.print_exc()
            sys.exit(1)


if __name__ == "__main__":
    run_migration()
