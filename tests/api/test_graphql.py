# ruff: noqa
# fmt: off
# flake8: noqa

# mypy: ignore-errors
from unittest.mock import MagicMock, patch

import pytest
from httpx import AsyncClient

from src.app.modules.authors.models import Author
from src.app.modules.posts.models import Post


# tests/api/test_graphql.py

@pytest.mark.anyio
async def test_graphql_query(client: AsyncClient, session) -> None:
    """
    Test GraphQL post fetching.
    """
    author = Author(name="GQL Author", slug="gql-auth")
    session.add(author)
    await session.commit()
    
    post = Post(
        title="GQL Post",
        slug="gql-post",
        content=[{"type": "paragraph", "text": "content"}],
        guid="gql-guid-1",
        permalink="/gql-post",
        status="publish",
        language="en"
    )
    session.add(post)
    # FIX 1: Flush post to DB so ID exists for Foreign Key
    await session.flush()
    
    from src.app.modules.links import PostAuthorLink
    session.add(PostAuthorLink(post_id=post.id, author_id=author.id))
    
    await session.commit()
    
    # FIX 2: Patch AsyncSessionLocal so Resolver sees the test transaction
    class MockSessionContext:
        def __init__(self, s): self.s = s
        async def __aenter__(self): return self.s
        async def __aexit__(self, *args): pass

    with patch("src.app.graphql.schema.AsyncSessionLocal", return_value=MockSessionContext(session)):
        query = """
        query {
            post(slug: "gql-post") {
                title
                slug
            }
        }
        """
        res = await client.post("/graphql", json={"query": query})
        assert res.status_code == 200
        data = res.json()
        
        if data.get("errors"):
            pytest.fail(f"GQL Errors: {data['errors']}")
            
        post_data = data["data"]["post"]
        assert post_data is not None
        assert post_data["title"] == "GQL Post"
