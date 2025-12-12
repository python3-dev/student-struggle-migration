import hashlib
from pathlib import Path
from typing import Optional
from uuid import UUID

import uuid6
from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlmodel import select

from src.app.core.deps import CurrentUser, SessionDep
from src.app.core.limiter import limiter
from src.app.modules.media.models import Media
from src.app.modules.media.service import analyze_image, transform_image

router = APIRouter()

UPLOAD_DIR = Path("postgres_data/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@router.post("/upload")
@limiter.limit("10/minute")
async def upload_file(
    request: Request,
    session: SessionDep,
    current_user: CurrentUser,
    file: UploadFile = File(...),
) -> dict[str, str]:
    """
    Upload a file with deduplication and automatic image analysis (BlurHash).

    Parameters
    ----------
    request : Request
        The raw request object (for rate limiting).
    session : SessionDep
        Database session.
    current_user : CurrentUser
        Authenticated user performing the upload.
    file : UploadFile
        The binary file stream.

    Returns
    -------
    dict
        Metadata including the status and resource URL.
    """
    if not file or not file.filename:
        raise HTTPException(status_code=422, detail="No file provided")

    if file.size == 0:
        raise HTTPException(status_code=422, detail="Empty file provided")

    file_uuid: uuid6.UUID = uuid6.uuid7()
    file_ext: str = file.filename.split(".")[-1] if file.filename else "bin"
    safe_filename: str = f"{file_uuid}.{file_ext}"
    file_path: Path = UPLOAD_DIR / safe_filename
    try:
        content: bytes = await file.read()
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read file")

    file_hash: str = hashlib.sha256(content).hexdigest()

    stmt = select(Media).where(Media.file_hash == file_hash)
    result = await session.execute(stmt)
    media_obj = result.scalars().first()

    if media_obj:
        return {
            "status": "exists",
            "media_id": str(media_obj.id),
            "url": media_obj.source_url,
            "blurhash": media_obj.blurhash or "",
        }

    try:
        with open(file_path, "wb") as f:
            f.write(content)
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"File upload failed: {e}")

    width, height, blurhash_str = await run_in_threadpool(analyze_image, content)

    media = Media(
        id=file_uuid,
        local_path=str(file_path),
        source_url=f"/static/{safe_filename}",
        mime_type=file.content_type,
        file_hash=file_hash,
        alt_text=file.filename,
        width=width,
        height=height,
        blurhash=blurhash_str,
    )
    session.add(media)
    await session.commit()
    await session.refresh(media)

    return {
        "status": "uploaded",
        "media_id": str(media.id),
        "url": media.source_url,
        "blurhash": blurhash_str or "",
    }


@router.get("/render/{media_id}")
async def render_image(
    media_id: UUID,
    session: SessionDep,
    w: Optional[int] = Query(default=None, gt=0, le=4096),
    h: Optional[int] = Query(default=None, gt=0, le=4096),
    q: int = Query(default=80, gt=0, le=100),
) -> StreamingResponse:
    """
    On-the-fly image optimization endpoint.

    Resizes images to requested dimensions and serves them as WebP.

    Parameters
    ----------
    media_id : UUID
        The ID of the media asset.
    w : Optional[int]
        Target width.
    h : Optional[int]
        Target height.
    q : int
        Quality (1-100).

    Returns
    -------
    StreamingResponse
        The binary image stream with correct content-type headers.
    """
    media = await session.get(Media, media_id)
    if not media:
        raise HTTPException(status_code=404, detail="Media not found")

    # If it's not an image, just redirect to the raw static file
    if not media.mime_type or not media.mime_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Asset is not an image")

    # Perform Transformation (CPU Bound)
    try:
        optimized_io = await run_in_threadpool(
            transform_image, file_path=media.local_path, width=w, height=h, quality=q
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Source file missing on disk")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Transformation failed: {str(e)}")

    return StreamingResponse(
        optimized_io,
        media_type="image/webp",
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "Content-Disposition": f'inline; filename="{media.id}.webp"',
        },
    )
