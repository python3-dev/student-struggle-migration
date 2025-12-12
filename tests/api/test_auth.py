# ruff: noqa
# fmt: off
# flake8: noqa

# mypy: ignore-errors

import pytest
from httpx import AsyncClient, Response
from unittest.mock import patch
from uuid import uuid4

from src.app.core.config import settings
from src.app.core.security import create_access_token, get_password_hash
from src.app.modules.auth.models import User, UserRole
from src.app.core.limiter import limiter
from src.app.main import app


@pytest.mark.anyio
async def test_get_access_token(client: AsyncClient, superuser: User) -> None:
    """Test valid login returns a token."""
    login_data: dict[str, str] = {
        "username": "admin@example.com",
        "password": "password",
    }
    response: Response = await client.post(
        f"{settings.API_V1_STR}/auth/login", data=login_data
    )
    assert response.status_code == 200
    tokens = response.json()
    assert "access_token" in tokens
    assert tokens["token_type"] == "bearer"


@pytest.mark.anyio
async def test_login_wrong_password(client: AsyncClient, superuser: User) -> None:
    """Test login failure."""
    login_data: dict[str, str] = {
        "username": "admin@example.com",
        "password": "wrong-password",
    }
    response: Response = await client.post(
        f"{settings.API_V1_STR}/auth/login", data=login_data
    )
    assert response.status_code == 400


@pytest.mark.anyio
async def test_rate_limiting_login(client: AsyncClient) -> None:
    """
    Test SOTA Rate Limiting.
    Note: We mock the limiter storage in memory for tests usually,
    but here we expect 400 (Bad Creds) or 429 depending on config.
    Assuming the limiter is active on the app.
    """
    limiter.enabled = True # FORCE ENABLE
    # Attempt 10 logins rapidly
    for _ in range(10):
        await client.post(
            f"{settings.API_V1_STR}/auth/login", data={"username": "x", "password": "y"}
        )

    # The last one should definitely be blocked
    response = await client.post(
        f"{settings.API_V1_STR}/auth/login", data={"username": "x", "password": "y"}
    )
    # slowapi returns 429 Too Many Requests
    assert response.status_code == 429


@pytest.mark.anyio
async def test_login_scenarios(client: AsyncClient, session) -> None:
    # DISABLE Rate Limiter for this test
    limiter.enabled = False 
    
    try:
        # 1. Login Failure (Wrong Email)
        res = await client.post(
            f"{settings.API_V1_STR}/auth/login", 
            data={"username": "wrong@example.com", "password": "x"}
        )
        assert res.status_code == 400

        # 2. Login Inactive User
        inactive = User(
            user_email="inactive@example.com", 
            user_login="inactive", 
            hashed_password=get_password_hash("pass"),
            role=UserRole.EDITOR,
            is_active=False,
            display_name="Inactive", # Fix NotNull
            user_nicename="inactive-user" 
        )
        session.add(inactive)
        await session.commit()
        
        res = await client.post(
            f"{settings.API_V1_STR}/auth/login", 
            data={"username": "inactive@example.com", "password": "pass"}
        )
        assert res.status_code == 400
    finally:
        limiter.enabled = True


@pytest.mark.anyio
async def test_permission_checks(client: AsyncClient, session) -> None:
    # Test: Access Admin route with invalid token
    # FIX: Use POST method because /admin/posts only accepts POST
    res = await client.post(
        f"{settings.API_V1_STR}/admin/posts",
        json={}, # Empty body is fine, auth check happens first
        headers={"Authorization": "Bearer invalid_token_string"}
    )
    assert res.status_code == 403

@pytest.mark.anyio
async def test_auth_me(client: AsyncClient, editor_token_headers: dict[str, str]) -> None:
    """Test /auth/me endpoint."""
    res = await client.get(
        f"{settings.API_V1_STR}/auth/me",
        headers=editor_token_headers
    )
    assert res.status_code == 200
    data = res.json()
    assert data["user_email"] == "editor@example.com"
    # FIXED: Check role
    assert data["role"] == "editor"

@pytest.mark.anyio
async def test_login_failures(client: AsyncClient, session) -> None:
    """Cover error branches in login_access_token."""
    limiter.enabled = False
    try:
        # 1. User Not Found (Wrong Email)
        res = await client.post(
            f"{settings.API_V1_STR}/auth/login", 
            data={"username": "ghost@x.com", "password": "x"}
        )
        assert res.status_code == 400

        # 2. Inactive User
        inactive = User(
            user_email="dead@x.com", user_login="dead", 
            hashed_password=get_password_hash("pass"),
            role=UserRole.EDITOR, is_active=False,
            display_name="Dead", user_nicename="dead"
        )
        session.add(inactive)
        await session.commit()
        
        res = await client.post(
            f"{settings.API_V1_STR}/auth/login", 
            data={"username": "dead@x.com", "password": "pass"}
        )
        assert res.status_code == 400
    finally:
        limiter.enabled = True

@pytest.mark.anyio
async def test_login_hash_rehash(client: AsyncClient, session) -> None:
    """
    Test the automatic hash upgrade logic.
    """
    limiter.enabled = False
    try:
        user = User(
            user_email="rehash@x.com", user_login="rehash",
            hashed_password="old_hash_format", 
            role=UserRole.EDITOR, is_active=True,
            display_name="Rehash", user_nicename="rehash"
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        old_hash = user.hashed_password
    
        # FIXED: Patch the specific reference in the router module
        # This guarantees the router sees the mock, even if imports are cached.
        with patch("app.modules.auth.router.security.verify_password", return_value=(True, True)):
            res = await client.post(
                f"{settings.API_V1_STR}/auth/login",
                data={"username": "rehash@x.com", "password": "new_password"}
            )
            # Debugging: Print error if it fails
            if res.status_code != 200:
                print(f"Login Failed: {res.json()}")
            
            assert res.status_code == 200
        
        # Verify DB was updated
        await session.refresh(user)
        assert user.hashed_password != old_hash
        assert user.hashed_password.startswith("$argon2")
    finally:
        limiter.enabled = True

@pytest.mark.anyio
async def test_get_current_user_invalid_token(client: AsyncClient):
    """Test malformed JWT token in Authorization header."""
    res = await client.get(
        f"{settings.API_V1_STR}/auth/me",
        headers={"Authorization": "Bearer not.a.real.token"}
    )
    assert res.status_code == 403
    assert res.json()["detail"] == "Could not validate credentials"

@pytest.mark.anyio
async def test_get_current_user_not_found(client: AsyncClient, session) -> None:
    """Test valid JWT token but user has been deleted from DB."""
    # FIXED: Removed role argument
    token = create_access_token(subject=str(uuid4()))
    res = await client.get(
        f"{settings.API_V1_STR}/auth/me",
        headers={"Authorization": f"Bearer {token}"}
    )
    assert res.status_code == 404

@pytest.mark.anyio
async def test_superuser_dependency(client: AsyncClient, session, editor_token_headers: dict[str, str]) -> None:
    """
    Test logic that requires Superuser but gets Editor.
    We inject a temporary route to test the 'get_current_superuser' dependency directly.
    """
    from src.app.core.deps import get_current_superuser
    from fastapi import Depends
    
    # Define a temporary route requiring Superuser privileges
    @app.get("/test-superuser-guard", dependencies=[Depends(get_current_superuser)])
    def superuser_route():
        return {"ok": True}
        
    # Attempt access with Editor token (Should fail)
    res = await client.get("/test-superuser-guard", headers=editor_token_headers)
    assert res.status_code == 403
    assert "Not enough privileges" in res.json()["detail"]

@pytest.mark.anyio
async def test_auth_logic_branches(client: AsyncClient, session) -> None:
    """Exhaustive test of login_access_token logic."""
    # Disable rate limiter for logic testing
    limiter.enabled = False
    try:
        # 1. User Not Found (Wrong Email)
        res = await client.post(
            f"{settings.API_V1_STR}/auth/login",
            data={"username": "ghost@x.com", "password": "any"}
        )
        assert res.status_code == 400
        assert "Incorrect email" in res.json()["detail"]

        # Setup Valid User
        user = User(
            user_email="valid@x.com", user_login="valid",
            hashed_password=get_password_hash("pass123"),
            role=UserRole.EDITOR, is_active=True,
            display_name="Valid", user_nicename="valid"
        )
        session.add(user)
        await session.commit()

        # 2. User Found, Wrong Password
        res = await client.post(
            f"{settings.API_V1_STR}/auth/login",
            data={"username": "valid@x.com", "password": "wrong_password"}
        )
        assert res.status_code == 400

        # 3. User Found, Correct Password, Inactive
        user.is_active = False
        session.add(user)
        await session.commit()
        
        res = await client.post(
            f"{settings.API_V1_STR}/auth/login",
            data={"username": "valid@x.com", "password": "pass123"}
        )
        assert res.status_code == 400
        assert "Inactive" in res.json()["detail"]

    finally:
        limiter.enabled = True

@pytest.mark.anyio
async def test_auth_me(client: AsyncClient, editor_token_headers: dict[str, str]) -> None:
    res = await client.get(
        f"{settings.API_V1_STR}/auth/me",
        headers=editor_token_headers
    )
    assert res.status_code == 200
    # Ensure Schema matches Model (Role check)
    assert res.json()["role"] == "editor"
