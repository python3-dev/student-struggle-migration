# ruff: noqa
# fmt: off
# flake8: noqa

# mypy: ignore-errors


from uuid import uuid4


import pytest
from httpx import AsyncClient, Response

from src.app.core.config import settings
from src.app.modules.authors.models import Author
from src.app.modules.posts.models import Post
from src.app.modules.taxonomy.models import Term

from unittest.mock import AsyncMock, patch
from src.app.api.admin import run_post_embedding_task, run_term_embedding_task
from src.app.modules.posts.models import PostRevision


@pytest.mark.anyio
async def test_create_author(
    client: AsyncClient, editor_token_headers: dict[str, str]
) -> str:
    """Editor should be able to create an author profile."""
    data: dict[str, str] = {
        "name": "Alan Turing",
        "slug": "alan-turing",
        "bio": "Father of computing",
    }
    response: Response = await client.post(
        f"{settings.API_V1_STR}/admin/authors", json=data, headers=editor_token_headers
    )
    assert response.status_code == 200
    content: dict[str, str] = response.json()
    assert content["name"] == "Alan Turing"
    assert "id" in content
    return content["id"]


@pytest.mark.anyio
async def test_create_post_workflow(
    client: AsyncClient, editor_token_headers: dict[str, str]
) -> None:
    """
    Integration Test:
    1. Create Author
    2. Create Post linked to Author
    3. Verify relationship
    """
    # 1. Create Author
    author_res: Response = await client.post(
        f"{settings.API_V1_STR}/admin/authors",
        json={"name": "Test Author", "slug": "test-auth"},
        headers=editor_token_headers,
    )
    author_id = author_res.json()["id"]

    # 2. Create Post
    post_data: dict[str, str] = {
        "title": "My First Post",
        "slug": "my-first-post",
        "content": [
    {"type": "paragraph", "text": "Hello <b>World</b>"},
    {"type": "heading", "level": 2, "text": "Subtitle"}
],
        "status": "publish",
        "language": "en",
    }
    # Pass author_id as a separate field or query param based on your schema?
    # In our schema, it was Body(...)
    payload = {"post_in": post_data, "author_id": author_id, "term_ids": []}

    # Note: Your router defined params as Body. FastAPI expects a specific JSON structure
    # if Body(...) is used multiple times. It merges them into one JSON object.
    response: Response = await client.post(
        f"{settings.API_V1_STR}/admin/posts",
        json={
            **post_data,
            "author_ids": [author_id],
            "term_ids": [],
        },  # Flat structure usually preferred
        headers=editor_token_headers,
    )

    # If the router signature was complex, we might need to adjust the payload structure.
    # Looking back at router code:
    # async def create_post(..., post_in: PostCreate, author_id: UUID = Body(...))
    # FastAPI usually expects: { "post_in": {...}, "author_id": "...", "term_ids": [] }
    # Let's try that structure if flattening fails, but let's assume flattened for now or adjust.

    # Actually, let's fix the Router in the previous step mentally.
    # If `post_in` is Pydantic, and `author_id` is Body, FastAPI expects:
    # {
    #   "post_in": { "title": "..." },
    #   "author_id": "uuid",
    #   "term_ids": []
    # }

    response = await client.post(
        f"{settings.API_V1_STR}/admin/posts",
        json={"post_in": post_data, "author_ids": [author_id], "term_ids": []},
        headers=editor_token_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "My First Post"
    assert data["authors"][0]["id"] == author_id


# --- Taxonomy Tests ---


@pytest.mark.anyio
async def test_admin_taxonomy_crud(
    client: AsyncClient, editor_token_headers: dict[str, str]
) -> None:
    # 1. Create
    payload = {"name": "Tech", "slug": "tech", "taxonomy": "category"}
    res = await client.post(
        f"{settings.API_V1_STR}/admin/terms", json=payload, headers=editor_token_headers
    )
    assert res.status_code == 200
    term_id = res.json()["id"]

    # 2. Update
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/terms/{term_id}",
        json={"name": "Technology"},
        headers=editor_token_headers,
    )
    assert res.status_code == 200
    assert res.json()["name"] == "Technology"

    # 3. Delete
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/terms/{term_id}", headers=editor_token_headers
    )
    assert res.status_code == 200


@pytest.mark.anyio
async def test_admin_taxonomy_errors(client: AsyncClient, editor_token_headers: dict[str, str]) -> None:
    fake_id = str(uuid4())
    # Update non-existent
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/terms/{fake_id}",
        json={"name": "Ghost"},
        headers=editor_token_headers,
    )
    assert res.status_code == 404

    # Delete non-existent
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/terms/{fake_id}", headers=editor_token_headers
    )
    assert res.status_code == 404


# --- Post Lifecycle Tests ---


@pytest.mark.anyio
async def test_admin_post_lifecycle(client: AsyncClient, session, editor_token_headers):
    # Setup Dependency: Author & Term
    author = Author(name="Tester", slug="tester")
    term = Term(name="Tag1", slug="tag1", taxonomy="tag")
    session.add(author)
    session.add(term)
    await session.commit()
    await session.refresh(author)
    await session.refresh(term)

    # 1. Create Post
    post_data = {
        "title": "CRUD Post",
        "slug": "crud-post",
        "content": [
    {"type": "paragraph", "text": "Hello <b>World</b>"},
    {"type": "heading", "level": 2, "text": "Subtitle"}
],
        "status": "draft",
        "language": "en",
    }
    # Payload format based on admin.py implementation
    res = await client.post(
        f"{settings.API_V1_STR}/admin/posts",
        json={
            "post_in": post_data,
            "author_ids": [str(author.id)],
            "term_ids": [str(term.id)],
        },
        headers=editor_token_headers,
    )
    assert res.status_code == 200
    data = res.json()
    post_id = data["id"]
    assert data["authors"][0]["id"] == str(author.id)

    # 2. Update Post (Change Title & Remove Tags)
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{post_id}",
        json={"post_update": {"title": "Updated CRUD Post"}, "term_ids": []},
        headers=editor_token_headers,
    )
    assert res.status_code == 200
    assert res.json()["title"] == "Updated CRUD Post"

    # 3. Delete Post
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/posts/{post_id}", headers=editor_token_headers
    )
    assert res.status_code == 200

    # Verify Deletion
    deleted = await session.get(Post, post_id)
    assert deleted is None


@pytest.mark.anyio
async def test_admin_post_errors(client: AsyncClient, editor_token_headers: dict[str, str]) -> None:
    fake_id = str(uuid4())
    # Update missing
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{fake_id}",
        json={"post_update": {"title": "Ghost"}},
        headers=editor_token_headers,
    )
    assert res.status_code == 404

    # Delete missing
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/posts/{fake_id}", headers=editor_token_headers
    )
    assert res.status_code == 404

@pytest.mark.anyio
async def test_admin_term_lifecycle(client: AsyncClient, editor_token_headers):
    """Cover create, update, delete for Terms."""
    # 1. Create
    res = await client.post(
        f"{settings.API_V1_STR}/admin/terms",
        json={"name": "News", "slug": "news", "taxonomy": "category"},
        headers=editor_token_headers
    )
    assert res.status_code == 200
    term_id = res.json()["id"]

    # 2. Update
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/terms/{term_id}",
        json={"name": "Breaking News"},
        headers=editor_token_headers
    )
    assert res.status_code == 200
    assert res.json()["name"] == "Breaking News"

    # 3. Delete
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/terms/{term_id}",
        headers=editor_token_headers
    )
    assert res.status_code == 200

    # 4. Verify Delete 404
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/terms/{term_id}",
        headers=editor_token_headers
    )
    assert res.status_code == 404

@pytest.mark.anyio
async def test_update_term_404(client: AsyncClient, editor_token_headers):
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/terms/{uuid4()}",
        json={"name": "Ghost"},
        headers=editor_token_headers
    )
    assert res.status_code == 404

# --- Post Tests ---

@pytest.mark.anyio
async def test_post_full_lifecycle(client: AsyncClient, session, editor_token_headers):
    """
    Covers: Create Post with Tags, Update Post (replace tags), Delete Post.
    """
    # Setup Dependency: Author & Term
    author = Author(name="Tester", slug="tester")
    term1 = Term(name="Tag1", slug="tag1", taxonomy="tag")
    term2 = Term(name="Tag2", slug="tag2", taxonomy="tag")
    session.add(author)
    session.add(term1)
    session.add(term2)
    await session.commit()
    await session.refresh(author)
    await session.refresh(term1)
    await session.refresh(term2)

    # 1. Create Post with Term1
    res = await client.post(
        f"{settings.API_V1_STR}/admin/posts",
        json={
            "post_in": {"title": "Lifecycle Post", "slug": "life", "content": [
    {"type": "paragraph", "text": "Hello <b>World</b>"},
    {"type": "heading", "level": 2, "text": "Subtitle"}
]},
            "author_ids": [str(author.id)],
            "term_ids": [str(term1.id)]
        },
        headers=editor_token_headers
    )
    assert res.status_code == 200
    post_id = res.json()["id"]

    # 2. Update Post: Switch from Term1 to Term2
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{post_id}",
        json={
            "post_update": {"title": "Updated Title"},
            "term_ids": [str(term2.id)]
        },
        headers=editor_token_headers
    )
    assert res.status_code == 200
    assert res.json()["title"] == "Updated Title"

    # 3. Delete Post
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/posts/{post_id}",
        headers=editor_token_headers
    )
    assert res.status_code == 200

    # 4. Verify Deletion
    deleted = await session.get(Post, post_id)
    assert deleted is None

@pytest.mark.anyio
async def test_post_errors_404(client: AsyncClient, editor_token_headers):
    fake_id = str(uuid4())
    # Update missing
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{fake_id}",
        json={"post_update": {"title": "Ghost"}},
        headers=editor_token_headers
    )
    assert res.status_code == 404

    # Delete missing
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/posts/{fake_id}",
        headers=editor_token_headers
    )
    assert res.status_code == 404


@pytest.mark.anyio
async def test_admin_update_post_404(client: AsyncClient, editor_token_headers: dict[str, str]) -> None:
    """Test updating a non-existent post."""
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{uuid4()}",
        json={"post_update": {"title": "Ghost"}},
        headers=editor_token_headers
    )
    assert res.status_code == 404

@pytest.mark.anyio
async def test_admin_delete_post_404(client: AsyncClient, editor_token_headers: dict[str, str]) -> None:
    """Test deleting a non-existent post."""
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/posts/{uuid4()}",
        headers=editor_token_headers
    )
    assert res.status_code == 404

@pytest.mark.anyio
async def test_admin_term_lifecycle(client: AsyncClient, editor_token_headers):
    # 1. Create
    res = await client.post(
        f"{settings.API_V1_STR}/admin/terms",
        json={"name": "News", "slug": "news", "taxonomy": "category"},
        headers=editor_token_headers
    )
    assert res.status_code == 200
    term_id = res.json()["id"]

    # 2. Update
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/terms/{term_id}",
        json={"name": "Breaking News"},
        headers=editor_token_headers
    )
    assert res.status_code == 200
    assert res.json()["name"] == "Breaking News"

    # 3. Delete
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/terms/{term_id}",
        headers=editor_token_headers
    )
    assert res.status_code == 200

@pytest.mark.anyio
async def test_admin_term_errors(client: AsyncClient, editor_token_headers):
    fake_id = str(uuid4())
    # Update 404
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/terms/{fake_id}",
        json={"name": "Ghost"},
        headers=editor_token_headers
    )
    assert res.status_code == 404

    # Delete 404
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/terms/{fake_id}",
        headers=editor_token_headers
    )
    assert res.status_code == 404

# --- Author Tests ---

@pytest.mark.anyio
async def test_admin_create_author(client: AsyncClient, editor_token_headers):
    res = await client.post(
        f"{settings.API_V1_STR}/admin/authors",
        json={"name": "New Author", "slug": "new-auth", "bio": "Bio"},
        headers=editor_token_headers
    )
    assert res.status_code == 200
    assert res.json()["slug"] == "new-auth"

# --- Post Tests (Exhaustive) ---

@pytest.mark.anyio
async def test_admin_post_full_logic(client: AsyncClient, session, editor_token_headers):
    """
    Covers: 
    - Create with Tags
    - Update fields ONLY (no tags)
    - Update tags (replace)
    - Update tags (clear)
    - Delete
    """
    # Setup
    author = Author(name="Tester", slug="tester")
    t1 = Term(name="T1", slug="t1", taxonomy="tag")
    t2 = Term(name="T2", slug="t2", taxonomy="tag")
    session.add(author)
    session.add(t1)
    session.add(t2)
    await session.commit()
    await session.refresh(author)
    await session.refresh(t1)
    await session.refresh(t2)

    # 1. Create with T1
    res = await client.post(
        f"{settings.API_V1_STR}/admin/posts",
        json={
            "post_in": {"title": "P1", "slug": "p1", "content": [
    {"type": "paragraph", "text": "Hello <b>World</b>"},
    {"type": "heading", "level": 2, "text": "Subtitle"}
], "language": "en"},
            "author_ids": [str(author.id)],
            "term_ids": [str(t1.id)]
        },
        headers=editor_token_headers
    )
    assert res.status_code == 200
    post_id = res.json()["id"]
    
    # 2. Update Metadata Only (term_ids=None implicit)
    # This hits the branch where term_ids is None
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{post_id}",
        json={"post_update": {"title": "P1 Updated"}},
        headers=editor_token_headers
    )
    assert res.status_code == 200
    assert res.json()["title"] == "P1 Updated"

    # 3. Update Tags (Switch T1 -> T2)
    # This hits the branch where term_ids is not None
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{post_id}",
        json={
            "post_update": {},
            "term_ids": [str(t2.id)]
        },
        headers=editor_token_headers
    )
    assert res.status_code == 200
    
    # 4. Clear Tags
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{post_id}",
        json={
            "post_update": {},
            "term_ids": []
        },
        headers=editor_token_headers
    )
    assert res.status_code == 200

    # 5. Delete
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/posts/{post_id}",
        headers=editor_token_headers
    )
    assert res.status_code == 200
    
    # Verify deletion in DB
    db_post = await session.get(Post, post_id)
    assert db_post is None

@pytest.mark.anyio
async def test_admin_post_errors(client: AsyncClient, editor_token_headers):
    fake = str(uuid4())
    # Update 404
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{fake}",
        json={"post_update": {"title": "Ghost"}},
        headers=editor_token_headers
    )
    assert res.status_code == 404

    # Delete 404
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/posts/{fake}",
        headers=editor_token_headers
    )
    assert res.status_code == 404

@pytest.mark.anyio
async def test_admin_terms_full_coverage(client: AsyncClient, editor_token_headers):
    """
    Targets admin.py: create_term, update_term, delete_term bodies.
    """
    # 1. Create (Lines 20-23)
    res = await client.post(
        f"{settings.API_V1_STR}/admin/terms",
        json={"name": "CovTerm", "slug": "cov-term", "taxonomy": "cat"},
        headers=editor_token_headers
    )
    assert res.status_code == 200
    t_id = res.json()["id"]

    # 2. Update (Lines 28-36)
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/terms/{t_id}",
        json={"name": "CovTerm Updated"},
        headers=editor_token_headers
    )
    assert res.status_code == 200
    assert res.json()["name"] == "CovTerm Updated"

    # 3. Update 404 (Line 30 check)
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/terms/{uuid4()}",
        json={"name": "X"},
        headers=editor_token_headers
    )
    assert res.status_code == 404

    # 4. Delete (Lines 41-46)
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/terms/{t_id}",
        headers=editor_token_headers
    )
    assert res.status_code == 200

    # 5. Delete 404 (Line 43 check)
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/terms/{t_id}", # Already deleted
        headers=editor_token_headers
    )
    assert res.status_code == 404

@pytest.mark.anyio
async def test_admin_authors_coverage(client: AsyncClient, editor_token_headers):
    """Targets admin.py: create_author body (53-54)."""
    res = await client.post(
        f"{settings.API_V1_STR}/admin/authors",
        json={"name": "AuthCov", "slug": "auth-cov"},
        headers=editor_token_headers
    )
    assert res.status_code == 200

@pytest.mark.anyio
async def test_admin_posts_complex_logic(client: AsyncClient, session, editor_token_headers):
    """
    Targets admin.py: create_post (81-91), update_post (102-131), delete_post (140-151).
    """
    # Setup
    author = Author(name="P", slug="p")
    tag = Term(name="T", slug="t", taxonomy="tag")
    session.add(author)
    session.add(tag)
    await session.commit()
    await session.refresh(author)
    await session.refresh(tag)

    # 1. Create with Tags (Hits lines 81-91)
    res = await client.post(
        f"{settings.API_V1_STR}/admin/posts",
        json={
            "post_in": {"title": "C", "slug": "c", "content": [
    {"type": "paragraph", "text": "Hello <b>World</b>"},
    {"type": "heading", "level": 2, "text": "Subtitle"}
], "language": "en"},
            "author_ids": [str(author.id)],
            "term_ids": [str(tag.id)]
        },
        headers=editor_token_headers
    )
    assert res.status_code == 200
    pid = res.json()["id"]

    # 2. Update Remove Tags (Hits 'if term_ids is not None' block)
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{pid}",
        json={"post_update": {}, "term_ids": []},
        headers=editor_token_headers
    )
    assert res.status_code == 200

    # 3. Update 404
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{uuid4()}",
        json={"post_update": {}},
        headers=editor_token_headers
    )
    assert res.status_code == 404

    # 4. Delete (Hits lines 140-151)
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/posts/{pid}",
        headers=editor_token_headers
    )
    assert res.status_code == 200

    # 5. Delete 404
    res = await client.delete(
        f"{settings.API_V1_STR}/admin/posts/{uuid4()}",
        headers=editor_token_headers
    )
    assert res.status_code == 404

@pytest.mark.anyio
async def test_post_revisions_workflow(
    client: AsyncClient, session, editor_token_headers: dict[str, str]
):
    """
    Covers:
    - Listing revisions (admin.py: 261-267)
    - Reverting revisions (admin.py: 279-324)
    """
    # 1. Setup: Create Author & Post
    author = Author(name="Rev Author", slug="rev-auth")
    session.add(author)
    await session.commit()
    await session.refresh(author)

    # Create Initial Post (Version 1)
    res = await client.post(
        f"{settings.API_V1_STR}/admin/posts",
        json={
            "post_in": {
                "title": "Version 1",
                "slug": "v1",
                "content": [{"type": "paragraph", "text": "Content V1"}],
                "status": "publish",
                "language": "en"
            },
            "author_ids": [str(author.id)],
            "term_ids": []
        },
        headers=editor_token_headers
    )
    assert res.status_code == 200
    post_id = res.json()["id"]

    # 2. Update Post to create a Revision (Version 2)
    # The 'update_post' endpoint in admin.py creates a PostRevision of the *previous* state
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{post_id}",
        json={
            "post_update": {
                "title": "Version 2",
                "content": [{"type": "paragraph", "text": "Content V2"}]
            }
        },
        headers=editor_token_headers
    )
    assert res.status_code == 200
    assert res.json()["title"] == "Version 2"

    # 3. List Revisions
    res = await client.get(
        f"{settings.API_V1_STR}/admin/posts/{post_id}/revisions",
        headers=editor_token_headers
    )
    assert res.status_code == 200
    revisions = res.json()
    assert len(revisions) >= 1
    # The revision should contain the data from Version 1
    target_revision_id = revisions[0]["id"]
    assert revisions[0]["title"] == "Version 1"

    # 4. Revert to Revision (Go back to Version 1)
    res = await client.post(
        f"{settings.API_V1_STR}/admin/posts/{post_id}/revisions/{target_revision_id}/revert",
        headers=editor_token_headers
    )
    assert res.status_code == 200
    reverted_post = res.json()
    
    # Verify Content is back to V1
    assert reverted_post["title"] == "Version 1"
    
    # Verify a new revision was created for V2 (the state we left)
    res = await client.get(
        f"{settings.API_V1_STR}/admin/posts/{post_id}/revisions",
        headers=editor_token_headers
    )
    new_revisions = res.json()
    assert len(new_revisions) == len(revisions) + 1
    assert new_revisions[0]["title"] == "Version 2"

@pytest.mark.anyio
async def test_revert_revision_errors(
    client: AsyncClient, session, editor_token_headers: dict[str, str]
):
    """
    Covers error branches in revert_post_revision.
    """
    # Setup
    author = Author(name="Err", slug="err")
    session.add(author)
    await session.commit()
    
    # Create Post
    post = Post(title="P", slug="p", content=[], guid="g", permalink="p")
    session.add(post)
    await session.commit()
    await session.refresh(post)

    # 1. Post Not Found
    res = await client.post(
        f"{settings.API_V1_STR}/admin/posts/{uuid4()}/revisions/{uuid4()}/revert",
        headers=editor_token_headers
    )
    assert res.status_code == 404

    # 2. Revision Not Found
    res = await client.post(
        f"{settings.API_V1_STR}/admin/posts/{post.id}/revisions/{uuid4()}/revert",
        headers=editor_token_headers
    )
    assert res.status_code == 404

    # 3. Revision belongs to different post
    # Create another post and a revision for it
    post2 = Post(title="P2", slug="p2", content=[], guid="g2", permalink="p2")
    session.add(post2)
    await session.commit()
    await session.refresh(post2)
    
    rev = PostRevision(post_id=post2.id, title="RevP2", slug="revp2", content=[])
    session.add(rev)
    await session.commit()
    await session.refresh(rev)

    # Try to apply P2's revision to P1
    res = await client.post(
        f"{settings.API_V1_STR}/admin/posts/{post.id}/revisions/{rev.id}/revert",
        headers=editor_token_headers
    )
    assert res.status_code == 400
    assert "Revision does not belong to this post" in res.json()["detail"]

@pytest.mark.anyio
async def test_background_task_helpers(session):
    """
    Directly tests the async helper functions used in background tasks.
    (admin.py lines 42-52)
    """
    # Setup Data
    term = Term(name="BG Term", slug="bg-term", taxonomy="tag")
    post = Post(title="BG Post", slug="bg-post", content=[], guid="bg", permalink="bg")
    session.add(term)
    session.add(post)
    await session.commit()
    await session.refresh(term)
    await session.refresh(post)

    # Mock the embedding services to avoid actual API calls/DB heavy lifting
    # assuming update_term_embedding / update_post_embedding are imported in admin.py
    with patch("src.app.api.admin.update_term_embedding", new_callable=AsyncMock) as mock_term_emb:
        await run_term_embedding_task(term.id)
        mock_term_emb.assert_called_once()

    with patch("src.app.api.admin.update_post_embedding", new_callable=AsyncMock) as mock_post_emb:
        await run_post_embedding_task(post.id)
        mock_post_emb.assert_called_once()

@pytest.mark.anyio
async def test_ai_agent_endpoints(
    client: AsyncClient, session, editor_token_headers: dict[str, str]
) -> None:
    # 1. Create DB Post
    post = Post(title="AI Post", slug="ai", content=[], guid="ai", permalink="ai", status="publish")
    session.add(post)
    await session.commit()
    
    # 2. Create Transient Mock Object (NOT attached to session)
    mock_post = Post(
        id=post.id,
        title=post.title,
        slug=post.slug,
        content=post.content,
        guid=post.guid,
        permalink=post.permalink,
        status=post.status,
        created_at=post.created_at,
        updated_at=post.updated_at,
        published_at=post.published_at
    )
    # Manually populate to satisfy Pydantic serialization
    mock_post.authors = []
    mock_post.terms = []
    mock_post.featured_media = []

    # Mock Services
    with patch("src.app.api.admin.ai_agent") as mock_agent, \
         patch("src.app.api.admin.query_service") as mock_query:
        
        # Return the SAFE mock object
        mock_query.search_posts_by_block = AsyncMock(return_value=[mock_post])
        mock_query.get_stats_by_block_type = AsyncMock(return_value=[{"type": "text", "count": 1}])
        
        tag_id = uuid4()
        link_id = uuid4()
        mock_agent.suggest_tags = AsyncMock(return_value=[{"id": tag_id, "name": "AI", "score": 0.9}])
        mock_agent.suggest_links = AsyncMock(return_value=[{"id": link_id, "title": "X", "slug": "x", "score": 0.9}])
        mock_agent.analyze_seo = AsyncMock(return_value={"score": 100, "summary": "G", "suggestions": [], "optimized_titles": [], "seo_description": "D"})

        # Run Tests
        res = await client.get(
            f"{settings.API_V1_STR}/admin/posts/search/blocks?type=paragraph&q=hello",
            headers=editor_token_headers
        )

        assert res.status_code == 200
        
        res = await client.get(f"{settings.API_V1_STR}/admin/stats/blocks", headers=editor_token_headers)
        assert res.status_code == 200
        
        res = await client.get(f"{settings.API_V1_STR}/admin/posts/{post.id}/agents/tags", headers=editor_token_headers)
        assert res.status_code == 200
