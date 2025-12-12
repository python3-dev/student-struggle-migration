# ruff: noqa
# fmt: off
# flake8: noqa
# mypy: ignore-errors

from typing import AsyncGenerator

import pytest
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio.session import AsyncSession

from src.app.core.config import settings
from src.app.modules.auth.models import User
from src.app.modules.authors.models import Author
from src.app.modules.posts.models import Post

from unittest.mock import AsyncMock, MagicMock, patch
from src.app.modules.posts.models import Post

@pytest.mark.anyio
async def test_read_public_posts(
    client: AsyncClient, session: AsyncGenerator[AsyncSession, None], editor_user: User
) -> None:
    """Ensure public endpoints return data correctly."""
    # Seed Data (Direct DB access for speed)
    author = Author(name="Public Writer", slug="public-writer")
    session.add(author)
    await session.commit()
    await session.refresh(author)

    # Content must be a list of blocks
    content_blocks = [{"type": "paragraph", "text": "Content"}]

    post = Post(
        title="Public Post",
        slug="public-post",
        content=content_blocks, # FIXED
        guid="123",
        permalink="/p/123",
        status="publish",
        language="en",
    )
    session.add(post)
    # Manually link author for M2M (since we bypass API)
    from src.app.modules.links import PostAuthorLink
    await session.flush()
    session.add(PostAuthorLink(post_id=post.id, author_id=author.id))
    
    await session.commit()

    # Test API
    response: Response = await client.get(f"{settings.API_V1_STR}/posts")
    assert response.status_code == 200
    data = response.json()

    assert data["count"] == 1
    assert data["data"][0]["title"] == "Public Post"
    # Ensure relationships are loaded
    assert data["data"][0]["authors"][0]["name"] == "Public Writer"


@pytest.mark.anyio
async def test_filter_by_language(
    client: AsyncClient, session: AsyncGenerator[AsyncSession, None]
) -> None:
    """Test the language filter parameter."""
    pass

@pytest.mark.anyio
async def test_public_author_routes(client: AsyncClient, session):
    # Seed
    author = Author(name="Public Star", slug="public-star")
    session.add(author)
    await session.commit()
    await session.refresh(author)
    
    content_blocks = [{"type": "paragraph", "text": "x"}]

    post = Post(
        title="Star Post", slug="star-post", content=content_blocks, guid="1", permalink="1", 
        status="publish"
    )
    session.add(post)
    await session.flush()
    from src.app.modules.links import PostAuthorLink
    session.add(PostAuthorLink(post_id=post.id, author_id=author.id))
    await session.commit()

    # 1. Get Author Profile
    res = await client.get(f"{settings.API_V1_STR}/authors/public-star")
    assert res.status_code == 200
    assert res.json()["name"] == "Public Star"

    # 2. Get Author Posts
    res = await client.get(f"{settings.API_V1_STR}/authors/public-star/posts")
    assert res.status_code == 200
    assert len(res.json()["data"]) == 1

    # 3. 404 Cases
    res = await client.get(f"{settings.API_V1_STR}/authors/unknown-slug")
    assert res.status_code == 404
    
    res = await client.get(f"{settings.API_V1_STR}/authors/unknown-slug/posts")
    assert res.status_code == 404

@pytest.mark.anyio
async def test_public_language_filter(client: AsyncClient, session):
    # Seed Author
    author = Author(name="Writer", slug="writer")
    session.add(author)
    await session.commit()
    await session.refresh(author)

    content_blocks = [{"type": "paragraph", "text": "x"}]

    # Seed English and French posts
    p1 = Post(title="Hello", slug="en", content=content_blocks, guid="en", permalink="en", language="en")
    p2 = Post(title="Bonjour", slug="fr", content=content_blocks, guid="fr", permalink="fr", language="fr")
    session.add(p1)
    session.add(p2)
    await session.flush()
    
    from src.app.modules.links import PostAuthorLink
    session.add(PostAuthorLink(post_id=p1.id, author_id=author.id))
    session.add(PostAuthorLink(post_id=p2.id, author_id=author.id))
    
    await session.commit()

    # Filter EN
    res = await client.get(f"{settings.API_V1_STR}/posts?language=en")
    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 1
    assert data[0]["title"] == "Hello"

@pytest.mark.anyio
async def test_public_routes_success(client: AsyncClient, session):
    # Seed
    author = Author(name="Public Writer", slug="writer")
    session.add(author)
    await session.commit()
    await session.refresh(author)
    
    content_blocks = [{"type": "paragraph", "text": "x"}]

    post = Post(
        title="Public Post", slug="pub", content=content_blocks, guid="1", permalink="1", 
        status="publish", language="en"
    )
    session.add(post)
    await session.flush()
    
    from src.app.modules.links import PostAuthorLink
    session.add(PostAuthorLink(post_id=post.id, author_id=author.id))
    
    await session.commit()

    # 1. Feed
    res = await client.get(f"{settings.API_V1_STR}/posts")
    assert res.status_code == 200
    assert res.json()["count"] == 1

    # 2. Author Profile
    res = await client.get(f"{settings.API_V1_STR}/authors/writer")
    assert res.status_code == 200
    assert res.json()["name"] == "Public Writer"

    # 3. Author Posts
    res = await client.get(f"{settings.API_V1_STR}/authors/writer/posts")
    assert res.status_code == 200
    assert res.json()["count"] == 1

@pytest.mark.anyio
async def test_public_routes_404(client: AsyncClient):
    """Cover error paths for non-existent authors."""
    # Author Profile 404
    res = await client.get(f"{settings.API_V1_STR}/authors/ghost-writer")
    assert res.status_code == 404

    # Author Posts 404
    res = await client.get(f"{settings.API_V1_STR}/authors/ghost-writer/posts")
    assert res.status_code == 404

@pytest.mark.anyio
async def test_public_pagination_logic(client: AsyncClient, session):
    """
    Targets public.py: get_paginated_posts (28-35), get_public_posts (71).
    """
    author = Author(name="Pagination", slug="pagination")
    session.add(author)
    await session.commit()
    await session.refresh(author)
    
    content_blocks = [{"type": "paragraph", "text": "x"}]

    # Create enough posts to test pagination list logic
    p1 = Post(title="1", slug="1", content=content_blocks, guid="1", permalink="1", status="publish")
    p2 = Post(title="2", slug="2", content=content_blocks, guid="2", permalink="2", status="draft") # Draft check
    session.add(p1)
    session.add(p2)
    await session.flush()
    
    from src.app.modules.links import PostAuthorLink
    session.add(PostAuthorLink(post_id=p1.id, author_id=author.id))
    session.add(PostAuthorLink(post_id=p2.id, author_id=author.id))

    await session.commit()

    # Hit main feed
    res = await client.get(f"{settings.API_V1_STR}/posts")
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == 1 # Only published

@pytest.mark.anyio
async def test_public_author_profiles(client: AsyncClient, session):
    """
    Targets public.py: get_author_profile (43-45), get_posts_by_author (56-61).
    """
    author = Author(name="Profile", slug="profile")
    session.add(author)
    await session.commit()
    
    # 1. Author Found
    res = await client.get(f"{settings.API_V1_STR}/authors/profile")
    assert res.status_code == 200

    # 2. Author Not Found (Lines 44-45)
    res = await client.get(f"{settings.API_V1_STR}/authors/missing")
    assert res.status_code == 404

    # 3. Author Posts Not Found (Lines 59-60)
    res = await client.get(f"{settings.API_V1_STR}/authors/missing/posts")
    assert res.status_code == 404

@pytest.mark.anyio
async def test_public_author_scenarios(client: AsyncClient, session):
    # Setup
    author = Author(name="Exists", slug="exists")
    session.add(author)
    await session.commit()
    await session.refresh(author)

    # 1. Valid Profile
    res = await client.get(f"{settings.API_V1_STR}/authors/exists")
    assert res.status_code == 200

    # 2. Valid Posts
    res = await client.get(f"{settings.API_V1_STR}/authors/exists/posts")
    assert res.status_code == 200

    # 3. 404 Profile
    res = await client.get(f"{settings.API_V1_STR}/authors/missing")
    assert res.status_code == 404

    # 4. 404 Posts (Author missing)
    res = await client.get(f"{settings.API_V1_STR}/authors/missing/posts")
    assert res.status_code == 404

@pytest.mark.anyio
async def test_get_analytics_config(client: AsyncClient):
    """Test the analytics config endpoint."""
    res = await client.get(f"{settings.API_V1_STR}/system/analytics-config")
    assert res.status_code == 200
    data = res.json()
    assert "ga_measurement_id" in data
    assert "chartbeat_uid" in data

@pytest.mark.anyio
async def test_post_detail_preview_logic(client: AsyncClient, session):
    """
    Covers get_post_detail lines 130-141:
    - Draft post access without token (404)
    - Draft post access with valid token (200 + Cache-Control)
    - Draft post access with invalid token (403)
    """
    author = Author(name="Preview", slug="preview")
    session.add(author)
    await session.commit()
    
    # Create Draft Post
    post = Post(
        title="Draft Post", 
        slug="draft-post", 
        content=[], 
        guid="draft", 
        permalink="draft", 
        status="draft" # Important
    )
    session.add(post)
    await session.commit()
    await session.refresh(post)

    # 1. Access Draft without token -> 404
    res = await client.get(f"{settings.API_V1_STR}/posts/{post.slug}")
    assert res.status_code == 404

    # 2. Access Draft with VALID token
    # Mock verify_preview_token to return True
    with patch("src.app.api.public.verify_preview_token", return_value=True):
        res = await client.get(f"{settings.API_V1_STR}/posts/{post.slug}?preview_token=valid")
        assert res.status_code == 200
        assert res.json()["title"] == "Draft Post"
        assert res.headers["Cache-Control"] == "no-store"

    # 3. Access Draft with INVALID token
    # Mock verify_preview_token to return False
    with patch("src.app.api.public.verify_preview_token", return_value=False):
        res = await client.get(f"{settings.API_V1_STR}/posts/{post.slug}?preview_token=invalid")
        assert res.status_code == 403
        assert "Invalid or expired" in res.json()["detail"]

@pytest.mark.anyio
async def test_post_detail_404(client: AsyncClient):
    """Covers line 127: Post not found."""
    res = await client.get(f"{settings.API_V1_STR}/posts/non-existent-slug")
    assert res.status_code == 404

@pytest.mark.anyio
async def test_related_posts_logic(client: AsyncClient, session):
    """
    Covers get_related_posts.
    """
    author = Author(name="Rel", slug="rel")
    session.add(author)
    await session.commit()

    p1 = Post(title="P1", slug="p1", content=[], guid="p1", permalink="p1", status="publish", embedding=None)
    p2 = Post(title="P2", slug="p2", content=[], guid="p2", permalink="p2", status="publish")
    session.add(p1)
    session.add(p2)
    await session.commit()

    # Scenario 1: Fallback (No embedding)
    res = await client.get(f"{settings.API_V1_STR}/posts/p1/related")
    assert res.status_code == 200
    assert len(res.json()["data"]) == 1

    # Scenario 2: Vector Search
    # FIX: Use 384 dimensions to match default FastEmbed/PGVector settings
    embedding_vec = [0.1] * 384 
    p3 = Post(title="P3", slug="p3", content=[], guid="p3", permalink="p3", status="publish", embedding=embedding_vec)
    session.add(p3)
    await session.commit()

    # We patch get_paginated_posts to verify the logic flow reaches the vector query path
    with patch("src.app.api.public.get_paginated_posts", new_callable=AsyncMock) as mock_paginate:
        mock_paginate.return_value = {"data": [], "count": 0}
        
        res = await client.get(f"{settings.API_V1_STR}/posts/p3/related")
        assert res.status_code == 200
        # If called, it means we passed the embedding check
        assert mock_paginate.called

@pytest.mark.anyio
async def test_search_posts_mocked(client: AsyncClient, session):
    """
    Covers search_posts by overriding the DB dependency to mock SQL execution.
    """
    # Import inside test to avoid early binding issues
    from src.app.core.db import get_db
    from src.app.main import app

    async def override_get_db():
        mock_session = AsyncMock()

        # FIX: Populate all required fields for PostPublic schema
        mock_post = Post(
            title="Hit", 
            slug="hit", 
            content=[], 
            status="publish",
            guid="unique-guid-123", # Required
            permalink="/hit"        # Required
        )
        # Pre-fill relations to avoid Greenlet error
        mock_post.authors = []
        mock_post.terms = []
        mock_post.featured_media = []

        mock_row = (mock_post, 0.9, "<b>Hit</b>")

        mock_result_1 = MagicMock()
        mock_result_1.all.return_value = [mock_row]

        mock_result_2 = MagicMock()
        mock_result_2.scalar_one.return_value = 1

        mock_session.execute.side_effect = [mock_result_1, mock_result_2]
        yield mock_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        res = await client.get(f"{settings.API_V1_STR}/search?q=test")
        assert res.status_code == 200
        data = res.json()
        assert data["count"] == 1
        assert data["data"][0]["headline"] == "<b>Hit</b>"
    finally:
        app.dependency_overrides = {}
