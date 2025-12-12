from typing import Any, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import selectinload
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.app.modules.posts.models import Post


class PostQueryService:
    """
    Advanced Query Service utilizing PostgreSQL 18+ JSON_TABLE features.
    Separates raw SQL logic from the Router.
    """

    async def search_posts_by_block(
        self,
        session: AsyncSession,
        block_type: str,
        content_query: Optional[str] = None,
        limit: int = 10,
    ) -> List[Post]:
        """
        Find posts containing a specific block type and optional text content.

        Utilizes JSON_TABLE to project the JSONB array into a virtual table
        for high-performance filtering.

        Parameters
        ----------
        session : AsyncSession
            Database session.
        block_type : str
            The type of block to search for (e.g., 'code', 'quote', 'image').
        content_query : Optional[str]
            Text to search for within that block's content fields.
        limit : int
            Max results.

        Returns
        -------
        List[Post]
            List of matching Post objects.
        """
        query = """
        SELECT p.*
        FROM post p,
        JSON_TABLE(p.content, '$[*]' COLUMNS (
            b_type text PATH '$.type',
            b_text text PATH '$.text',
            b_lang text PATH '$.language',
            b_alt text PATH '$.alt'
        )) AS blocks
        WHERE blocks.b_type = :block_type
        """

        params: dict[str, Any] = {"block_type": block_type, "limit": limit}

        if content_query:
            # Flexible search: Check text, code language, or image alt text
            query += """
            AND (
                blocks.b_text ILIKE :content
                OR blocks.b_lang ILIKE :content
                OR blocks.b_alt ILIKE :content
            )
            """
            params["content"] = f"%{content_query}%"

        query += " ORDER BY p.published_at DESC LIMIT :limit"

        # Execute raw SQL but map results back to the SQLModel Entity
        stmt = text(query)

        statement = (
            select(Post)
            .from_statement(stmt)
            .options(
                selectinload(Post.authors),
                selectinload(Post.terms),
                selectinload(Post.featured_media),
            )
        )
        result = await session.execute(statement, params)
        return result.scalars().all()  # type: ignore

    async def get_stats_by_block_type(self, session: AsyncSession) -> list[dict]:
        """
        Aggregate statistics on content usage.
        Example: How many 'image' blocks exist across all posts?
        """
        query = text("""
            SELECT blocks.b_type, COUNT(*) as count
            FROM post p,
            JSON_TABLE(p.content, '$[*]' COLUMNS (
                b_type text PATH '$.type'
            )) AS blocks
            GROUP BY blocks.b_type
            ORDER BY count DESC
        """)

        result = await session.execute(query)
        return [{"type": row[0], "count": row[1]} for row in result.all()]
