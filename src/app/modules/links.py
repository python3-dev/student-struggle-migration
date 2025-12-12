from typing import Optional
from uuid import UUID

from sqlmodel import Field, SQLModel


class PostTermLink(SQLModel, table=True):
    """
    Many-to-Many Link Table between Posts and Terms.
    Defined here to avoid circular imports between 'posts' and 'taxonomy'.
    """

    post_id: Optional[UUID] = Field(
        default=None, primary_key=True, foreign_key="post.id"
    )
    term_id: Optional[UUID] = Field(
        default=None, primary_key=True, foreign_key="term.id"
    )


class PostAuthorLink(SQLModel, table=True):
    """
    Many-to-Many Link Table between Posts and Authors.
    Replaces the single 'author_id' Foreign Key.
    """

    post_id: Optional[UUID] = Field(
        default=None, primary_key=True, foreign_key="post.id"
    )
    author_id: Optional[UUID] = Field(
        default=None, primary_key=True, foreign_key="author.id"
    )
