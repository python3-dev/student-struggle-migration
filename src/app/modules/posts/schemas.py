from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, HttpUrl, computed_field

from src.app.modules.posts.blocks import ContentBlock


class AuthorPublic(BaseModel):
    """
    Public profile information for an author.
    """

    id: UUID
    name: str
    model_config = ConfigDict(from_attributes=True)


class PostBase(BaseModel):
    """
    Shared attributes for post creation and display.
    """

    title: str
    content: list[ContentBlock]
    excerpt: str | None = None
    status: str = "publish"
    slug: str
    language: str = "en"

    meta_title: str | None = None
    meta_description: str | None = None
    canonical_url: HttpUrl | None = None
    og_image_url: HttpUrl | None = None


class PostCreate(PostBase):
    """
    Payload for creating a new post.
    """

    pass


class PostUpdate(BaseModel):
    """
    Payload for updating an existing post (partial update).
    """

    title: str | None = None
    content: list[ContentBlock] | None = None
    slug: str | None = None
    language: str | None = None
    excerpt: str | None = None
    status: str | None = None
    meta_title: str | None = None
    meta_description: str | None = None
    canonical_url: HttpUrl | None = None
    og_image_url: HttpUrl | None = None


class TermPublic(BaseModel):
    """
    Public taxonomy term information.
    """

    id: UUID
    name: str
    slug: str
    taxonomy: str
    model_config = ConfigDict(from_attributes=True)


class AnalyticsMetadata(BaseModel):
    """
    Standardized metadata for frontend analytics trackers (Chartbeat, Parse.ly).
    """

    authors_string: str
    sections_string: str
    tags_string: str
    publication_date: str
    page_title: str
    page_path: str


class PostPublic(PostBase):
    """
    Standard public representation of a post.
    """

    id: UUID
    guid: str
    published_at: datetime
    authors: list[AuthorPublic] = []
    terms: list[TermPublic] = []

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    def analytics(self) -> AnalyticsMetadata:
        """
        Generate flattened metadata for analytics scripts.
        """
        # Flatten Authors: "Alice, Bob"
        auth_str = ", ".join([a.name for a in self.authors]) if self.authors else ""

        # Flatten Sections (Categories) vs Tags
        categories = [t.name for t in self.terms if t.taxonomy == "category"]
        tags = [t.name for t in self.terms if t.taxonomy == "tag"]

        # Chartbeat usually expects the first category as "Section"
        sect_str = categories[0] if categories else "General"
        tag_str = ", ".join(tags)

        return AnalyticsMetadata(
            authors_string=auth_str,
            sections_string=sect_str,
            tags_string=tag_str,
            publication_date=self.published_at.isoformat(),
            page_title=self.meta_title or self.title,
            page_path=f"/posts/{self.slug}",  # Or use permalink
        )


class PostSearchHit(PostPublic):
    """
    Augmented post schema for search results.

    Attributes
    ----------
    rank : float
        Relevance score calculated by PostgreSQL ts_rank.
    headline : str
        Snippet of text with query terms highlighted (<b>...</b>).
    """

    rank: float
    headline: str


class PostList(BaseModel):
    """
    Paginated list of posts.
    """

    data: List[PostPublic]
    count: int


class PostSearchResults(BaseModel):
    """
    Paginated list of search results with metadata.
    """

    data: List[PostSearchHit]
    count: int
    query: str


class PostRevisionPublic(BaseModel):
    """
    Schema for displaying a single revision entry metadata.
    """

    id: UUID
    post_id: UUID
    title: str
    slug: str
    excerpt: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
