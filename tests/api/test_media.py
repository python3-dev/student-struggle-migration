# ruff: noqa
# fmt: off
# flake8: noqa

import pytest
from httpx import AsyncClient

from unittest.mock import patch

from src.app.core.config import settings


@pytest.mark.anyio
async def test_media_upload_flow(client: AsyncClient, editor_token_headers: dict[str, str]) -> None:
    """
    Test the full media upload lifecycle:
    1. Upload a file (Success)
    2. Upload the same file again (Deduplication)
    """
    # 1. First Upload
    file_content = b"fake image content unique"
    files = {"file": ("test_image.jpg", file_content, "image/jpeg")}

    response = await client.post(
        f"{settings.API_V1_STR}/media/upload", files=files, headers=editor_token_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "uploaded"
    assert "media_id" in data
    media_id = data["media_id"]

    # 2. Duplicate Upload (Same content, different filename)
    files_dup = {"file": ("test_image_dup.jpg", file_content, "image/jpeg")}
    response_dup = await client.post(
        f"{settings.API_V1_STR}/media/upload",
        files=files_dup,
        headers=editor_token_headers,
    )
    # Should return 200 OK but point to existing ID
    assert response_dup.status_code == 200
    data_dup = response_dup.json()
    assert data_dup["status"] == "exists"
    assert data_dup["media_id"] == media_id


@pytest.mark.anyio
async def test_media_upload_failure(client: AsyncClient, editor_token_headers: dict[str, str]) -> None:
    """Test handling of upload errors (e.g. missing file)."""
    # Sending empty body instead of files
    response = await client.post(
        f"{settings.API_V1_STR}/media/upload", headers=editor_token_headers
    )
    assert response.status_code == 422  # Validation Error

@pytest.mark.anyio
async def test_media_upload_io_error(client: AsyncClient, editor_token_headers: dict[str, str]) -> None:
    """
    Simulate a disk/IO error during file write to verify 500 handling.
    """
    files = {"file": ("test.jpg", b"content", "image/jpeg")}

    with patch("builtins.open", side_effect=OSError("Disk Full")):
        res = await client.post(
            f"{settings.API_V1_STR}/media/upload",
            files=files,
            headers=editor_token_headers
        )
        assert res.status_code == 500
