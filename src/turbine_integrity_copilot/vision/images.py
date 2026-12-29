"""Check an image file before it is sent to the model."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

MAX_IMAGE_BYTES = 10_000_000
MAX_PIXELS = 25_000_000


def read_jpeg(path: Path) -> bytes:
    """The file's bytes, or ValueError if it is missing, too large, corrupt or not a JPEG."""
    if not path.is_file() or path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("no such image, or too large")
    data = path.read_bytes()
    try:
        with Image.open(io.BytesIO(data)) as image:
            # The size comes from the header, so check it before decoding any pixels.
            if image.format != "JPEG" or image.width * image.height > MAX_PIXELS:
                raise ValueError("not a JPEG of acceptable size")
            image.load()
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("corrupt image") from exc
    return data
