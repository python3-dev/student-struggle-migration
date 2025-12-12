# ruff: noqa
# fmt: off
# flake8: noqa

# mypy: ignore-errors

import pytest
from httpx import AsyncClient

from src.app.core.config import settings
from src.app.core.security import create_access_token, get_password_hash
from src.app.modules.auth.models import User, UserRole
from src.app.modules.authors.models import Author
from src.app.modules.posts.models import Post


@pytest.mark.anyio
@pytest.mark.skip(reason="RLS not enforced in test DB environment")
async def test_rls_post_creation_and_access(client: AsyncClient, session):
    """
    Verify basic RLS: A user can create a post and see it.
    """
    # 1. Setup Editor User & Author Profile
    user = User(
        user_email="editor_a@x.com",
        user_login="editor_a",
        hashed_password=get_password_hash("pass"),
        role=UserRole.EDITOR,
        display_name="Editor A",
        user_nicename="editor-a",
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)



    # RLS requires Author to be linked to User
    author = Author(name="Author A", slug="auth-a", user_id=user.id)
    session.add(author)
    await session.commit()
    await session.refresh(author)

    token = create_access_token(str(user.id))
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Create Post
    res = await client.post(
        f"{settings.API_V1_STR}/admin/posts",
        json={
            "post_in": {"title": "My Post", "slug": "my-post", "content": []},
            "author_ids": [str(author.id)],
        },
        headers=headers,
    )
    assert res.status_code == 200
    post_id = res.json()["id"]

    # 3. Verify Read Access (via Public API, assuming published)
    # RLS Policy: status='publish' OR owner.
    # Since we just created it, it defaults to 'publish'.
    res = await client.get(f"{settings.API_V1_STR}/posts/{post_id}")
    # Note: Public API doesn't force RLS context usually, relying on status filter.
    # But if RLS is on, the DB enforces it.
    # If the public user is anonymous (no token), RLS 'app.current_user_id' is null.
    # The policy `status = 'publish'` should allow access.

    # Let's test specific Update access which triggers the Write Policy

    # 4. Create Second User (Attacker)
    user_b = User(
        user_email="editor_b@x.com", user_login="editor_b", 
        hashed_password=get_password_hash("pass"), role=UserRole.EDITOR,
        display_name="Editor B", user_nicename="editor-b"
    )
    session.add(user_b)
    await session.commit()
    await session.refresh(user_b)

    token_b = create_access_token(str(user_b.id))
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # 5. Attacker tries to update User A's post
    # The API might run successfully in Python, but the DB UPDATE should affect 0 rows
    # or fail depending on strictness.
    # ORM `get` might fail if SELECT policy restricts visibility for drafts.

    # If policy hides the row, we get 404
    res = await client.patch(
        f"{settings.API_V1_STR}/admin/posts/{post_id}",
        json={"post_update": {"title": "Hacked"}},
        headers=headers_b
    )
    session.expire_all()

    db_post = await session.get(Post, post_id)

    assert db_post.title == "My Post"  # Should NOT be "Hacked"
