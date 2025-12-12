from sqlmodel import Field, SQLModel

from src.app.core.base_model import TimestampModel, UUIDModel


class MediaBase(SQLModel):
    """
    Shared properties for Media assets.
    """

    source_url: str = Field(unique=True, index=True, max_length=4096)
    local_path: str = Field(max_length=2048)
    mime_type: str | None = Field(default=None, max_length=100)
    alt_text: str | None = Field(default=None, max_length=1024)

    width: int | None = Field(default=None, description="Image width in pixels")
    height: int | None = Field(default=None, description="Image height in pixels")
    blurhash: str | None = Field(
        default=None, max_length=100, description="BlurHash LQIP string"
    )


class Media(MediaBase, UUIDModel, TimestampModel, table=True):
    """
    Media Database Model.

    Attributes
    ----------
    file_hash : str
        MD5 or SHA256 hash of the file content.
        Used for deduplication logic during upload.
    """

    file_hash: str = Field(index=True, max_length=256)
