import logging
from typing import List
from uuid import UUID

import instructor
from openai import AsyncOpenAI
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.app.core.config import settings
from src.app.modules.ai.schemas import LinkSuggestion, SEOAnalysisResult, TagSuggestion
from src.app.modules.posts.models import Post
from src.app.modules.taxonomy.models import Term

logger = logging.getLogger(__name__)


class AgentService:
    """
    Orchestrator for AI Agents using local vector search and external LLMs.
    """

    def __init__(self) -> None:
        self.openai_client = None
        if settings.OPENAI_API_KEY:
            self.openai_client = instructor.from_openai(
                AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
            )

    async def suggest_tags(
        self, session: AsyncSession, post_id: UUID, limit: int = 5
    ) -> List[TagSuggestion]:
        """
        Auto-Tagger Agent.
        Finds Terms semantically similar to the Post using vector cosine distance.

        Parameters
        ----------
        session : AsyncSession
            Database session.
        post_id : UUID
            The ID of the post to analyze.
        limit : int
            Max number of suggestions.

        Returns
        -------
        List[TagSuggestion]
            List of suggested tags.
        """
        post = await session.get(Post, post_id)
        if not post or post.embedding is None:
            return []

        query = (
            select(Term)
            .order_by(Term.embedding.cosine_distance(post.embedding))
            .limit(limit)
        )
        result = await session.execute(query)
        terms = result.scalars().all()

        return [TagSuggestion(id=t.id, name=t.name, score=0.99) for t in terms]

    async def suggest_links(
        self, session: AsyncSession, post_id: UUID, limit: int = 5
    ) -> List[LinkSuggestion]:
        """
        Linker Agent.
        Finds related Posts using semantic vector search.

        Parameters
        ----------
        session : AsyncSession
            Database session.
        post_id : UUID
            The ID of the source post.
        limit : int
            Max number of suggestions.

        Returns
        -------
        List[LinkSuggestion]
            List of related posts.
        """
        post = await session.get(Post, post_id)
        if not post or post.embedding is None:
            return []

        query = (
            select(Post)
            .where(Post.id != post_id)
            .where(Post.status == "publish")
            .order_by(Post.embedding.cosine_distance(post.embedding))
            .limit(limit)
        )
        result = await session.execute(query)
        posts = result.scalars().all()

        return [
            LinkSuggestion(id=p.id, title=p.title, slug=p.slug, score=0.9)
            for p in posts
        ]

    async def analyze_seo(
        self, session: AsyncSession, post_id: UUID
    ) -> SEOAnalysisResult:
        """
        SEO Guard Agent.
        Uses an LLM to analyze post content for readability and SEO.

        Parameters
        ----------
        session : AsyncSession
            Database session.
        post_id : UUID
            The ID of the post to analyze.

        Returns
        -------
        SEOAnalysisResult
            Structured SEO analysis.

        Raises
        ------
        ValueError
            If the post is not found.
        """
        if not self.openai_client:
            return SEOAnalysisResult(
                score=0,
                summary="AI Configuration Missing",
                suggestions=["Configure OPENAI_API_KEY"],
                optimized_titles=[],
                seo_description="",
            )

        post = await session.get(Post, post_id)
        if not post:
            raise ValueError("Post not found")

        from src.app.modules.posts.embedding_service import flatten_content

        text_content = flatten_content(post.content)
        context = f"Title: {post.title}\nExcerpt: {post.excerpt}\nContent: {text_content[:3000]}..."

        resp = await self.openai_client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            response_model=SEOAnalysisResult,
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert SEO editor for a news publication.",
                },
                {
                    "role": "user",
                    "content": f"Analyze this article and provide structured SEO advice:\n\n{context}",
                },
            ],
        )
        return resp
