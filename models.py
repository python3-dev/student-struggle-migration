from datetime import datetime
from typing import Optional

from sqlmodel import Field, Relationship, SQLModel


class PostTermLink(SQLModel, table=True):
    """
    Many-to-Many Link Table between Posts and Terms.

    Attributes
    ----------
    post_id : int | None
        Foreign key referencing the Post table.
    term_id : int | None
        Foreign key referencing the Term table.
    """

    post_id: int | None = Field(default=None, primary_key=True, foreign_key="post.id")
    term_id: int | None = Field(default=None, primary_key=True, foreign_key="term.id")


class Media(SQLModel, table=True):
    """
    Represents a downloaded media asset.

    Attributes
    ----------
    id : int | None
        The WordPress ID or None for embedded assets.
    source_url : str
        The original remote URL of the asset.
    local_path : str
        The relative path where the file is saved locally.
    mime_type : str | None
        The MIME type of the file.
    file_hash : str
        MD5 hash of the file content for deduplication.
    alt_text : str | None
        Alternative text for accessibility.
    """

    id: int | None = Field(default=None, primary_key=True)
    source_url: str = Field(index=True, unique=True)
    local_path: str
    mime_type: str | None = None
    file_hash: str = Field(index=True)
    alt_text: str | None = None


class ContentBase(SQLModel):
    """
    Shared attributes for Posts and Pages.

    Attributes
    ----------
    id : int | None
        The WordPress ID of the content.
    guid : str
        The Globally Unique Identifier.
    title : str
        The content title.
    slug : str
        The URL slug.
    permalink : str
        The full relative path to safeguard the original link structure.
    content : str
        The full HTML content rewritten with local paths.
    excerpt : str | None
        The content summary.
    author_id : int
        Foreign key referencing the User table.
    featured_media_id : int | None
        Foreign key referencing the Media table for the thumbnail.
    parent_id : int | None
        Foreign key referencing a parent Post.
    status : str
        Publishing status.
    post_type : str
        The type of content.
    published_at : datetime
        Local publication time.
    published_gmt : datetime
        GMT publication time.
    modified_at : datetime
        Last modification time.
    menu_order : int
        Ordering index.
    """

    id: int | None = Field(default=None, primary_key=True)
    guid: str = Field(index=True, unique=True)
    title: str = Field(index=True)
    slug: str = Field(index=True)
    permalink: str = Field(index=True)
    content: str
    excerpt: str | None = None
    author_id: int = Field(foreign_key="user.id", index=True)
    featured_media_id: int | None = Field(
        default=None, foreign_key="media.id", index=True
    )
    parent_id: int | None = Field(default=None, foreign_key="post.id", index=True)
    status: str = Field(default="publish", index=True)
    post_type: str = Field(index=True)
    published_at: datetime
    published_gmt: datetime
    modified_at: datetime
    menu_order: int = Field(default=0)


class User(SQLModel, table=True):
    """
    WordPress User.

    Attributes
    ----------
    id : int | None
        Primary Key.
    user_login : str
        Unique login username.
    display_name : str
        Publicly visible name.
    user_nicename : str
        URL-friendly version of the username.
    user_email : str
        Contact email.
    posts : list["Post"]
        Relationship to authored posts.
    """

    id: int | None = Field(default=None, primary_key=True)
    user_login: str = Field(unique=True, index=True)
    display_name: str
    user_nicename: str = Field(unique=True, index=True)
    user_email: str

    posts: list["Post"] = Relationship(back_populates="author")


class Term(SQLModel, table=True):
    """
    WordPress Taxonomies.

    Attributes
    ----------
    id : int | None
        Primary Key.
    name : str
        The term name.
    slug : str
        Unique URL slug.
    taxonomy : str
        The taxonomy type.
    description : str | None
        Description of the term.
    count : int
        Count of associated posts.
    posts : list["Post"]
        Many-to-Many relationship to Posts.
    """

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    slug: str = Field(unique=True, index=True)
    taxonomy: str = Field(index=True)
    description: str | None = None
    count: int = Field(default=0)

    posts: list["Post"] = Relationship(back_populates="terms", link_model=PostTermLink)


class Post(ContentBase, table=True):
    """
    WordPress Post/Page.

    Attributes
    ----------
    author : User | None
        Relationship to the author.
    parent : Optional["Post"]
        Relationship to the parent post.
    children : list["Post"]
        Relationship to child posts.
    terms : list[Term]
        Relationship to associated categories/tags.
    featured_media : Media | None
        Relationship to the featured image.
    """

    author: User | None = Relationship(back_populates="posts")

    parent: Optional["Post"] = Relationship(
        back_populates="children",
        sa_relationship_kwargs={"remote_side": "Post.id"},
    )
    children: list["Post"] = Relationship(back_populates="parent")

    terms: list[Term] = Relationship(back_populates="posts", link_model=PostTermLink)
    featured_media: Media | None = Relationship()
