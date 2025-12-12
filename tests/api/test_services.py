# ruff: noqa
# fmt: off
# flake8: noqa

# mypy: ignore-errors

import io
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import numpy as np
import pytest
from PIL import Image

from src.app.modules.ai.schemas import SEOAnalysisResult
from src.app.modules.ai.service import AgentService
from src.app.modules.media.service import analyze_image, transform_image
from src.app.modules.posts.embedding_service import (
    flatten_content,
    generate_vector,
    update_post_embedding,
)
from src.app.modules.posts.feed_service import FeedGenerator
from src.app.modules.posts.models import Post


# --- Media Service Tests ---
def test_analyze_image_valid():
    """Test analyzing a valid image returns dims and hash."""
    img = Image.new("RGB", (100, 50), color="red")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    width, height, blurhash = analyze_image(buf.getvalue())
    assert width == 100
    assert height == 50
    assert isinstance(blurhash, str)


def test_analyze_image_invalid():
    """Test analyzing junk bytes returns None."""
    width, height, blurhash = analyze_image(b"not an image")
    assert width is None


def test_transform_image() -> None:
    """Test image resizing logic."""
    img = Image.new("RGB", (100, 100), color="blue")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    
    # We need to write this buffer to a temp file because transform_image takes a file_path
    import tempfile
    import os
    
    # Create temp file
    fd, path = tempfile.mkstemp(suffix=".jpg")
    try:
        with os.fdopen(fd, 'wb') as tmp:
            tmp.write(buf.getvalue())
            
        # Resize
        output = transform_image(path, width=50)
        
        # Verify
        output.seek(0)
        output_img = Image.open(output)
        # PIL might not detect format from BytesIO immediately without load
        # But for WEBP it usually does. If not, check format attribute explicitly.
        assert output_img.format == "WEBP"
        assert output_img.width == 50
    finally:
        os.remove(path)


# --- Feed Service Tests ---
def test_feed_generation() -> None:
    """Test RSS and Sitemap XML generation."""
    post = Post(
        id=uuid4(),
        title="Test Post",
        slug="test-post",
        excerpt="Summary",
        content=[],
        guid="123",
        permalink="/test",
    )
    # Mock author relationship if accessed
    post.authors = []

    gen = FeedGenerator("https://example.com")

    rss = gen.generate_rss([post])
    assert b"<rss" in rss
    assert b"Test Post" in rss

    sitemap = gen.generate_sitemap_news([post])
    assert b"urlset" in sitemap
    assert b"google.com/schemas/sitemap-news" in sitemap


# --- Embedding Service Tests ---
@pytest.mark.anyio
async def test_embedding_logic() -> None:
    """Test flattening and vector generation."""
    blocks: list[dict[str, str]] = [
        {"type": "paragraph", "text": "Hello"},
        {"type": "image", "caption": "Cat"},
    ]
    text = flatten_content(blocks)
    assert "Hello" in text
    assert "Cat" in text

    # Mock FastEmbed to avoid downloading model
    with patch(
        "src.app.modules.posts.embedding_service._embedding_model"
    ) as mock_model:
        mock_model.embed.return_value = [[0.1, 0.2, 0.3]]
        vector: list[float] = await generate_vector("test")
        assert len(vector) == 3


@pytest.mark.anyio
async def test_update_post_embedding_flow():
    """Test database update logic for embeddings."""
    mock_session = MagicMock()
    # Mock getting a post
    mock_post = Post(title="T", content=[])
    mock_session.get = AsyncMock(return_value=mock_post)
    mock_session.execute = AsyncMock()
    mock_session.commit = AsyncMock()

    with patch(
        "src.app.modules.posts.embedding_service.generate_vector", return_value=[0.1]
    ):
        await update_post_embedding(uuid4(), mock_session)

    mock_session.execute.assert_called()
    mock_session.commit.assert_called()


# --- AI Agent Service Tests ---
@pytest.mark.anyio
async def test_seo_agent():
    """Test SEO analysis using mocked OpenAI."""
    service = AgentService()
    # Mock the client
    service.openai_client = MagicMock()
    service.openai_client.chat.completions.create = AsyncMock(
        return_value=SEOAnalysisResult(
            score=100,
            summary="Good",
            suggestions=[],
            optimized_titles=[],
            seo_description="Desc",
        )
    )

    mock_session = MagicMock()
    mock_session.get = AsyncMock(return_value=Post(title="T", content=[]))

    result = await service.analyze_seo(mock_session, uuid4())
    assert result.score == 100
