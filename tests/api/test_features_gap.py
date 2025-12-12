# ruff: noqa
# fmt: off
# flake8: noqa

# mypy: ignore-errors


import pytest
from httpx import AsyncClient

from src.app.core.config import settings
from src.app.modules.posts.models import Post


@pytest.mark.anyio
async def test_feeds_endpoints(client: AsyncClient, session):
    """Test RSS and Sitemap endpoints."""
    # Seed content
    post = Post(
        title="Feed Post", slug="feed", content=[], guid="feed", permalink="/feed"
    )
    session.add(post)
    await session.commit()

    # RSS
    res = await client.get(f"{settings.API_V1_STR}/feed/rss")
    assert res.status_code == 200
    assert "application/xml" in res.headers["content-type"]
    assert "<rss" in res.text

    # Sitemap
    res = await client.get(f"{settings.API_V1_STR}/feed/sitemap-news.xml")
    assert res.status_code == 200
    assert "application/xml" in res.headers["content-type"]
    assert "urlset" in res.text


@pytest.mark.anyio
async def test_webhook_crud(client: AsyncClient, superuser_token_headers: dict[str, str]) -> None:
    payload = {
        "url": "https://example.com/hook",
        "description": "Test Hook",
        "events": ["post.created"],
    }
    # IMPORTANT: Use /webhooks (no /admin) if api_router prefix is /webhooks
    # If the router code itself has no internal prefix, this is correct.
    res = await client.post(
        f"{settings.API_V1_STR}/webhooks",
        json=payload,
        headers=superuser_token_headers,
    )
    assert res.status_code == 200


@pytest.mark.anyio
async def test_json_table_search(client: AsyncClient, session, editor_token_headers):
    """Test the JSON_TABLE specialized search endpoint."""
    # Seed Post with Code Block
    post = Post(
        title="Code Post",
        slug="code-post",
        content=[{"type": "code", "language": "python", "code": "print(1)"}],
        guid="code",
        permalink="/code",
    )
    session.add(post)
    await session.commit()

    # Search
    res = await client.get(
        f"{settings.API_V1_STR}/admin/posts/search/blocks",
        params={"type": "code", "q": "python"},
        headers=editor_token_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert len(data) >= 1
    assert data[0]["title"] == "Code Post"

    # Stats
    res = await client.get(
        f"{settings.API_V1_STR}/admin/stats/blocks", headers=editor_token_headers
    )
    assert res.status_code == 200
    assert any(item["type"] == "code" for item in res.json())
