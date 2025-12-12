from typing import List, Optional
from uuid import UUID

import strawberry

from src.app.modules.authors.models import Author as AuthorModel
from src.app.modules.posts.models import Post as PostModel


# SOTA Fix: Explicitly define JSON scalar to prevent 'Unexpected type typing.Any' error
@strawberry.scalar(
    description="The `JSON` scalar type represents JSON values.",
    serialize=lambda v: v,
    parse_value=lambda v: v,
)
class JSON:
    pass


@strawberry.type
class MediaType:
    id: UUID
    source_url: str
    alt_text: Optional[str]
    width: Optional[int]
    height: Optional[int]
    blurhash: Optional[str]


@strawberry.type
class AuthorType:
    id: UUID
    name: str
    slug: str
    bio: Optional[str]
    avatar: Optional[MediaType]

    @classmethod
    def from_model(cls, instance: AuthorModel) -> "AuthorType":
        return cls(
            id=instance.id,
            name=instance.name,
            slug=instance.slug,
            bio=instance.bio,
            avatar=MediaType(
                id=instance.avatar.id,
                source_url=instance.avatar.source_url,
                alt_text=instance.avatar.alt_text,
                width=instance.avatar.width,
                height=instance.avatar.height,
                blurhash=instance.avatar.blurhash,
            )
            if instance.avatar
            else None,
        )


@strawberry.type
class TermType:
    id: UUID
    name: str
    slug: str
    taxonomy: str


@strawberry.type
class PostType:
    id: UUID
    guid: str
    title: str
    slug: str
    excerpt: Optional[str]

    # Using the explicit scalar class defined above
    content: JSON

    published_at: str

    authors: List[AuthorType]
    featured_media: Optional[MediaType]
    terms: List[TermType]

    @classmethod
    def from_model(cls, instance: PostModel) -> "PostType":
        return cls(
            id=instance.id,
            guid=instance.guid,
            title=instance.title,
            slug=instance.slug,
            excerpt=instance.excerpt,
            content=instance.content,  # List[dict] -> JSON
            published_at=instance.published_at.isoformat(),
            authors=[AuthorType.from_model(a) for a in instance.authors],
            featured_media=MediaType(
                id=instance.featured_media.id,
                source_url=instance.featured_media.source_url,
                alt_text=instance.featured_media.alt_text,
                width=instance.featured_media.width,
                height=instance.featured_media.height,
                blurhash=instance.featured_media.blurhash,
            )
            if instance.featured_media
            else None,
            terms=[
                TermType(id=t.id, name=t.name, slug=t.slug, taxonomy=t.taxonomy)
                for t in instance.terms
            ],
        )
