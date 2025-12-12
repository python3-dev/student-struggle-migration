import logging
from uuid import UUID

import numpy as np
from fastembed import TextEmbedding  # type: ignore
from sqlalchemy import text
from sqlmodel.ext.asyncio.session import AsyncSession

from src.app.modules.posts.models import Post
from src.app.modules.taxonomy.models import Term

logger = logging.getLogger(__name__)

# Initialize model once (Lazy loading)
# This will download the model (~80MB) on first use or startup.
_embedding_model = TextEmbedding("BAAI/bge-small-en-v1.5")


def flatten_content(blocks: list[dict]) -> str:
    """
    Convert structured JSONB blocks into a single string for embedding.

    Parameters
    ----------
    blocks : list[dict]
        The list of content blocks from the post.

    Returns
    -------
    str
        Concatenated text content suitable for vectorization.
    """
    text_parts = []
    for block in blocks:
        block_type = block.get("type")
        if block_type in ["paragraph", "heading", "quote"]:
            content = block.get("text", "")
            if content:
                text_parts.append(content)
        elif block_type == "image":
            caption = block.get("caption", "")
            alt = block.get("alt", "")
            if caption:
                text_parts.append(caption)
            if alt:
                text_parts.append(alt)

    return " ".join(text_parts)


async def generate_vector(text_content: str) -> list[float]:
    """
    Generate a vector embedding for a given string using FastEmbed.

    Parameters
    ----------
    text_content : str
        The input text to embed.

    Returns
    -------
    list[float]
        The vector embedding (384 dimensions).
    """
    if not text_content:
        return [0.0] * 384
    embedding_list = list(_embedding_model.embed([text_content]))
    return np.array(embedding_list[0]).tolist()


async def update_post_embedding(post_id: UUID, session: AsyncSession) -> None:
    """
    Generate and save the vector embedding for a post.

    Parameters
    ----------
    post_id : UUID
        The primary key of the post.
    session : AsyncSession
        The database session.
    """
    try:
        post = await session.get(Post, post_id)
        if not post:
            return

        content_text = flatten_content(post.content)
        full_text = f"{post.title} {post.excerpt or ''} {content_text}"

        vector = await generate_vector(full_text)

        stmt = text("UPDATE post SET embedding = :vector WHERE id = :id").bindparams(
            vector=vector, id=post_id
        )
        await session.execute(stmt)
        await session.commit()
        logger.info(f"Generated embedding for Post {post_id}")

    except Exception as e:
        logger.error(f"Failed to generate embedding for Post {post_id}: {e}")


async def update_term_embedding(term_id: UUID, session: AsyncSession) -> None:
    """
    Generate and save the vector embedding for a taxonomy term.

    Parameters
    ----------
    term_id : UUID
        The primary key of the term.
    session : AsyncSession
        The database session.
    """
    try:
        term = await session.get(Term, term_id)
        if not term:
            return

        full_text = f"{term.name} {term.description or ''}"
        vector = await generate_vector(full_text)

        stmt = text("UPDATE term SET embedding = :vector WHERE id = :id").bindparams(
            vector=vector, id=term_id
        )
        await session.execute(stmt)
        await session.commit()
        logger.info(f"Generated embedding for Term {term_id}")

    except Exception as e:
        logger.error(f"Failed to generate embedding for Term {term_id}: {e}")
