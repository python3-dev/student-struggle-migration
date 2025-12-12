from typing import TYPE_CHECKING, Any, List, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, Index
from sqlmodel import Field, Relationship, SQLModel

from src.app.core.base_model import TimestampModel, UUIDModel
from src.app.modules.links import PostTermLink

if TYPE_CHECKING:
    from src.app.modules.posts.models import Post


class TermBase(SQLModel):
    """
    Base attributes for a Taxonomy Term.

    Attributes
    ----------
    name : str
        The display name of the term.
    slug : str
        The URL-friendly slug.
    taxonomy : str
        The type of taxonomy (e.g., 'category', 'tag').
    description : str | None
        Optional description of the term.
    """

    name: str = Field(index=True, max_length=200)
    slug: str = Field(unique=True, index=True, max_length=200)
    taxonomy: str = Field(index=True, max_length=32)
    description: Optional[str] = None


class Term(TermBase, UUIDModel, TimestampModel, table=True):
    """
    Database model for Taxonomy Terms with vector support.

    Attributes
    ----------
    count : int
        Cached count of associated posts.
    embedding : Any
        Vector embedding for semantic search (384 dimensions).
    posts : List[Post]
        List of posts associated with this term.
    """

    count: int = Field(default=0, description="Cached count of associated posts")
    embedding: Any = Field(sa_column=Column(Vector(384)))

    posts: List["Post"] = Relationship(back_populates="terms", link_model=PostTermLink)

    __table_args__ = (
        Index(
            "ix_term_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
