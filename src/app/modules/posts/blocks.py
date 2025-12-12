from typing import Literal, Optional, Union

from pydantic import BaseModel, Field

# --- Primitive Blocks ---


class ParagraphBlock(BaseModel):
    type: Literal["paragraph"] = "paragraph"
    text: str  # Can contain inline HTML like <b> or <i>, will be sanitized


class HeadingBlock(BaseModel):
    type: Literal["heading"] = "heading"
    level: int = Field(ge=1, le=6)
    text: str


class ImageBlock(BaseModel):
    type: Literal["image"] = "image"
    url: str
    alt: str
    caption: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None


class QuoteBlock(BaseModel):
    type: Literal["quote"] = "quote"
    text: str
    citation: Optional[str] = None


class CodeBlock(BaseModel):
    type: Literal["code"] = "code"
    language: str = "text"
    code: str


class EmbedBlock(BaseModel):
    """For YouTube, Tweets, etc."""

    type: Literal["embed"] = "embed"
    provider: str
    url: str


# --- Polymorphic Container ---

# This Union allows Pydantic to automatically validate
# which block type is being passed based on the 'type' field.
ContentBlock = Union[
    ParagraphBlock, HeadingBlock, ImageBlock, QuoteBlock, CodeBlock, EmbedBlock
]
