# ruff: noqa
# fmt: off
# flake8: noqa

# mypy: ignore-errors

import pyotp
import pytest
from httpx import AsyncClient

from src.app.core.config import settings
from src.app.core.limiter import limiter
from src.app.modules.auth.models import User


@pytest.mark.anyio
async def test_totp_flow(
    client: AsyncClient, session, editor_user: User, editor_token_headers
):
    """
    Test the complete TOTP lifecycle: Setup -> Enable -> Login -> Disable.
    """
    limiter.enabled = False
    try:
        res = await client.post(
            f"{settings.API_V1_STR}/auth/totp/setup", headers=editor_token_headers
        )
        assert res.status_code == 200
        data = res.json()
        secret = data["secret"]
        assert "qr_code" in data

        # 2. Enable TOTP (Verify)
        totp = pyotp.TOTP(secret)
        code = totp.now()

        res = await client.post(
            f"{settings.API_V1_STR}/auth/totp/enable",
            json={"code": code},
            headers=editor_token_headers,
        )
        assert res.status_code == 200
        assert res.json()["totp_enabled"] is True

        # 3. Login with TOTP enabled (Should return PreAuthToken)
        # Refresh user from DB to ensure updated state
        await session.refresh(editor_user)

        res = await client.post(
            f"{settings.API_V1_STR}/auth/login",
            data={"username": "editor@example.com", "password": "password"},
        )
        assert res.status_code == 200
        login_data = res.json()
        assert login_data.get("action") == "2fa_required"
        temp_token = login_data["temp_token"]

        # 4. Finalize Login (Verify Code)
        code_login = totp.now()
        res = await client.post(
            f"{settings.API_V1_STR}/auth/login/totp",
            params={"temp_token": temp_token},
            json={"code": code_login},
        )
        assert res.status_code == 200
        assert "access_token" in res.json()

        # 5. Disable TOTP
        res = await client.post(
            f"{settings.API_V1_STR}/auth/totp/disable", headers=editor_token_headers
        )
        assert res.status_code == 200
        assert res.json()["totp_enabled"] is False
    finally:
        limiter.enabled = True


@pytest.mark.anyio
async def test_totp_failures(
    client: AsyncClient, editor_user: User, editor_token_headers
):
    """
    Test error paths for TOTP endpoints.
    """
    # Enable failure (Not setup)
    res = await client.post(
        f"{settings.API_V1_STR}/auth/totp/enable",
        json={"code": "123456"},
        headers=editor_token_headers,
    )
    assert res.status_code == 400
    assert "TOTP not setup" in res.json()["detail"]

    # Finalize login failure (Bad Token)
    res = await client.post(
        f"{settings.API_V1_STR}/auth/login/totp",
        params={"temp_token": "invalid_jwt"},
        json={"code": "123456"},
    )
    assert res.status_code == 403

    # Finalize login failure (Wrong Scope)
    # Create a valid token but with wrong scope
    from src.app.core.security import create_access_token

    bad_scope_token = create_access_token(editor_user.id)
    res = await client.post(
        f"{settings.API_V1_STR}/auth/login/totp",
        params={"temp_token": bad_scope_token},
        json={"code": "123456"},
    )
    assert res.status_code == 403
