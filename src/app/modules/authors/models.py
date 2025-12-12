from typing import TYPE_CHECKING, List, Optional
from uuid import UUID

from sqlmodel import Field, Relationship, SQLModel

from src.app.core.base_model import TimestampModel, UUIDModel
from src.app.modules.links import PostAuthorLink

if TYPE_CHECKING:
    from src.app.modules.auth.models import User
    from src.app.modules.media.models import Media
    from src.app.modules.posts.models import Post


class AuthorBase(SQLModel):
    """
    Base properties for an Author profile.

    Attributes
    ----------
    name : str
        Display name of the author.
    slug : str
        URL-friendly identifier.
    bio : str | None
        Short biography.
    email : str | None
        Public contact email.
    website : str | None
        Personal website URL.
    """

    name: str = Field(index=True, max_length=200)
    slug: str = Field(unique=True, index=True)
    bio: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None


class Author(AuthorBase, UUIDModel, TimestampModel, table=True):
    """
    Database model for Authors.

    Attributes
    ----------
    avatar_media_id : UUID | None
        Link to the Media table for the profile image.
    user_id : UUID | None
        Link to the User table for RLS ownership checks.
    """

    avatar_media_id: Optional[UUID] = Field(default=None, foreign_key="media.id")
    user_id: Optional[UUID] = Field(default=None, foreign_key="user.id", index=True)

    posts: List["Post"] = Relationship(
        back_populates="authors", link_model=PostAuthorLink
    )
    avatar: Optional["Media"] = Relationship()
    user: Optional["User"] = Relationship()
