"""Check an image file, and strip its metadata, before it is sent to the model."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps

MAX_IMAGE_BYTES = 10_000_000
MAX_PIXELS = 25_000_000
ORIENTATION = 0x0112

SOI, EOI, SOS = b"\xff\xd8", 0xD9, 0xDA
APP0, APP2, APP14, APP15, COM = 0xE0, 0xE2, 0xEE, 0xEF, 0xFE


def _keep(marker: int, body: bytes) -> bytes | None:
    """The segment body to send, or None to drop the segment."""
    if marker == APP0:
        # The JFIF header without any thumbnail. Other APP0 blocks are thumbnails.
        return body[:12] + b"\x00\x00" if body.startswith(b"JFIF\x00") else None
    if marker == APP2:
        return body if body.startswith(b"ICC_PROFILE\x00") else None  # colour profile
    if marker == APP14:
        return body if body.startswith(b"Adobe") else None  # needed to decode colours
    if APP0 <= marker <= APP15 or marker == COM:
        return None  # EXIF and GPS, XMP, IPTC, maker notes, comments
    return body


def strip_metadata(data: bytes) -> bytes:
    """The same picture without EXIF, GPS, XMP, comments, thumbnails or trailing bytes.

    Nothing is re-encoded. Raises ValueError if the file's structure cannot be followed.
    """
    if not data.startswith(SOI):
        raise ValueError("not a JPEG")
    out = bytearray(SOI)
    at = 2
    while at + 1 < len(data):
        if data[at] != 0xFF:
            raise ValueError("corrupt image")
        marker = data[at + 1]
        if marker == 0xFF:  # fill byte
            at += 1
            continue
        if marker == EOI:
            return bytes(out + b"\xff\xd9")  # anything after the picture is left behind
        length = int.from_bytes(data[at + 2 : at + 4], "big")
        end = at + 2 + length
        if length < 2 or end > len(data):
            raise ValueError("corrupt image")
        body = _keep(marker, data[at + 4 : end])
        if body is not None:
            out += bytes((0xFF, marker)) + (len(body) + 2).to_bytes(2, "big") + body
        at = end
        if marker == SOS:
            # Picture data runs to the next marker; FF00 and restart markers are part of it.
            while at + 1 < len(data):
                at = data.find(b"\xff", at)
                if at < 0 or at + 1 >= len(data):
                    raise ValueError("corrupt image")
                following = data[at + 1]
                if following == 0x00 or 0xD0 <= following <= 0xD7:
                    at += 2
                elif following == 0xFF:
                    at += 1
                else:
                    break
            out += data[end:at]
    raise ValueError("corrupt image")


def read_jpeg(path: Path) -> bytes:
    """The picture with its metadata removed.

    Raises ValueError if the file is missing, too large, corrupt or not a JPEG.
    """
    if not path.is_file() or path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("no such image, or too large")
    data = path.read_bytes()
    try:
        # Only the JPEG decoder is tried, whatever the bytes claim to be.
        with Image.open(io.BytesIO(data), formats=("JPEG",)) as image:
            # The size comes from the header, so check it before decoding any pixels.
            if image.format != "JPEG" or image.width * image.height > MAX_PIXELS:
                raise ValueError("not a JPEG of acceptable size")
            image.load()
            if image.getexif().get(ORIENTATION, 1) != 1:
                # Without its tag a rotated photo would reach the model sideways: turn it first.
                upright = io.BytesIO()
                ImageOps.exif_transpose(image).save(upright, "JPEG", quality=95)
                data = upright.getvalue()
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("corrupt image") from exc
    return strip_metadata(data)
