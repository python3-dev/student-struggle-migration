from datetime import datetime
from typing import TYPE_CHECKING, Any, List, Optional
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, Computed, Index
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlmodel import Field, Relationship, SQLModel

from src.app.core.base_model import TimestampModel, UUIDModel
from src.app.modules.links import PostAuthorLink, PostTermLink

if TYPE_CHECKING:
    from src.app.modules.authors.models import Author
    from src.app.modules.media.models import Media
    from src.app.modules.taxonomy.models import Term


class PostBase(SQLModel):
    """
    Shared properties for Posts and Pages.
    """

    guid: str = Field(unique=True, index=True, max_length=255)
    title: str = Field(index=True, max_length=512)
    slug: str = Field(unique=True, index=True, max_length=200)
    permalink: str = Field(max_length=512)

    # Structured Content (JSONB)
    content: List[dict] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False)
    )

    excerpt: Optional[str] = None
    status: str = Field(default="publish", index=True, max_length=20)
    post_type: str = Field(default="post", index=True, max_length=20)
    menu_order: int = Field(default=0)
    language: str = Field(default="en", index=True, max_length=10)

    meta_title: Optional[str] = Field(default=None, max_length=255)
    meta_description: Optional[str] = Field(default=None, max_length=500)
    canonical_url: Optional[str] = Field(default=None, max_length=2048)
    og_image_url: Optional[str] = Field(default=None, max_length=2048)

    published_at: datetime = Field(default_factory=datetime.now)
    published_gmt: datetime = Field(default_factory=datetime.now)
    modified_at: datetime = Field(default_factory=datetime.now)


class Post(PostBase, UUIDModel, TimestampModel, table=True):
    """
    The Core Content Model.
    """

    featured_media_id: Optional[UUID] = Field(
        default=None, foreign_key="media.id", index=True
    )
    parent_id: Optional[UUID] = Field(default=None, foreign_key="post.id", index=True)

    # SOTA: Full-Text Search Vector (Corrected)
    # We use explicit Column + Computed for maximum compatibility
    search_vector: Any = Field(
        sa_column=Column(
            TSVECTOR,
            Computed(
                "to_tsvector('simple', title || ' ' || COALESCE(excerpt, ''))",
                persisted=True,
            ),
        )
    )
    embedding: Any = Field(sa_column=Column(Vector(384)))
    # Relationships
    authors: List["Author"] = Relationship(
        back_populates="posts", link_model=PostAuthorLink
    )

    featured_media: Optional["Media"] = Relationship()
    parent: Optional["Post"] = Relationship(
        back_populates="children",
        sa_relationship_kwargs={"remote_side": "Post.id"},
    )
    children: List["Post"] = Relationship(back_populates="parent")
    terms: List["Term"] = Relationship(back_populates="posts", link_model=PostTermLink)

    revisions: List["PostRevision"] = Relationship(
        back_populates="post", sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )

    __table_args__ = (
        Index("ix_post_search_vector", "search_vector", postgresql_using="gin"),
        Index("ix_post_content_jsonb", "content", postgresql_using="gin"),
        Index(
            "ix_post_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": 16, "ef_construction": 64},
        ),
    )


class PostRevision(UUIDModel, table=True):
    """
    Immutable snapshot of a Post state.
    """

    post_id: UUID = Field(foreign_key="post.id", index=True)

    title: str = Field(max_length=512)
    content: List[dict] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False)
    )
    excerpt: Optional[str] = None
    slug: str = Field(max_length=200)

    meta_title: Optional[str] = Field(default=None, max_length=255)
    meta_description: Optional[str] = Field(default=None, max_length=500)

    created_at: datetime = Field(default_factory=datetime.now)
    revision_author_id: Optional[UUID] = Field(default=None, index=True)

    post: "Post" = Relationship(back_populates="revisions")
