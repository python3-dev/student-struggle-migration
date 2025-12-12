import io
from typing import Optional, Tuple

import blurhash
from PIL import Image


def analyze_image(
    file_bytes: bytes,
) -> Tuple[Optional[int], Optional[int], Optional[str]]:
    """
    Analyze image bytes to extract dimensions and generate a BlurHash.

    This function is CPU-bound and should be executed within a threadpool.

    Parameters
    ----------
    file_bytes : bytes
        Raw binary content of the uploaded file.

    Returns
    -------
    Tuple[Optional[int], Optional[int], Optional[str]]
        A tuple containing (width, height, blurhash_string).
        Returns (None, None, None) if the file is not a valid image.
    """
    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            if img.mode != "RGB":
                img = img.convert("RGB")

            width, height = img.size

            small_img: Image.Image = img.resize((32, 32))

            buffered = io.BytesIO()
            small_img.save(buffered, format="JPEG")
            buffered.seek(0)

            hash_str = blurhash.encode(
                image=buffered,
                x_components=4,
                y_components=3,
            )

            return width, height, hash_str
    except Exception:
        return None, None, None


def transform_image(
    file_path: str,
    width: Optional[int] = None,
    height: Optional[int] = None,
    quality: int = 80,
) -> io.BytesIO:
    """
    Resize and optimize an image from the local filesystem.

    Parameters
    ----------
    file_path : str
        Absolute path to the source image.
    width : Optional[int]
        Target width. If provided without height, maintains aspect ratio.
    height : Optional[int]
        Target height.
    quality : int
        Output JPEG/WebP quality (1-100).

    Returns
    -------
    io.BytesIO
        In-memory binary stream of the optimized image (WebP format).
    """
    with Image.open(file_path) as img:
        if width and not height:
            aspect = img.height / img.width
            height = int(width * aspect)
        elif height and not width:
            aspect = img.width / img.height
            width = int(height * aspect)
        elif width and height:
            pass

        if width and height:
            img = img.resize((width, height), Image.Resampling.LANCZOS)

        output = io.BytesIO()
        img.save(output, format="WEBP", quality=quality)
        output.seek(0)
        return output
