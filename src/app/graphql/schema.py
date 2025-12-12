from typing import List, Optional

import strawberry
from sqlalchemy.orm import selectinload
from sqlmodel import desc, select

from src.app.core.db import AsyncSessionLocal
from src.app.core.security import verify_preview_token
from src.app.graphql.types import PostType
from src.app.modules.posts.models import Post


@strawberry.type
class Query:
    @strawberry.field
    async def post(
        self, slug: str, preview_token: Optional[str] = None
    ) -> Optional[PostType]:
        """
        Fetch a single post by slug with all relationships loaded.
        Supports previewing drafts via 'preview_token'.
        """
        async with AsyncSessionLocal() as session:
            query = (
                select(Post)
                .where(Post.slug == slug)
                .options(
                    selectinload(Post.authors),
                    selectinload(Post.featured_media),
                    selectinload(Post.terms),
                )
            )
            result = await session.execute(query)
            post = result.scalars().first()

            if not post:
                return None

            if post.status != "publish":
                if not preview_token:
                    return None

                if not verify_preview_token(preview_token, post.id):
                    return None

            return PostType.from_model(post)

    @strawberry.field
    async def posts(
        self, limit: int = 10, offset: int = 0, tag_slug: Optional[str] = None
    ) -> List[PostType]:
        """
        Fetch paginated posts list.
        Always restricted to published content.
        """
        async with AsyncSessionLocal() as session:
            query = (
                select(Post)
                .where(Post.status == "publish")
                .options(
                    selectinload(Post.authors),
                    selectinload(Post.featured_media),
                    selectinload(Post.terms),
                )
                .order_by(desc(Post.published_at))
                .limit(limit)
                .offset(offset)
            )

            result = await session.execute(query)
            posts = result.scalars().all()
            return [PostType.from_model(post) for post in posts]


schema = strawberry.Schema(query=Query)
