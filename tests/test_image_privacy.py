from __future__ import annotations

import io

import pytest
from PIL import Image

from turbine_integrity_copilot.vision.images import read_jpeg, strip_metadata

SECRET = "SECRET-OWNER"


def _picture(size=(48, 32)) -> Image.Image:
    image = Image.new("RGB", size, (200, 30, 30))
    image.paste((30, 30, 200), (0, 0, size[0] // 2, size[1]))  # left half blue
    return image


def _jpeg(image=None, **options) -> bytes:
    buffer = io.BytesIO()
    (image or _picture()).save(buffer, "JPEG", **options)
    return buffer.getvalue()


def _exif(orientation: int = 1) -> Image.Exif:
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x013B] = SECRET  # artist
    exif.get_ifd(0x8825)[1] = "N"  # GPS latitude reference
    exif.get_ifd(0x8825)[2] = (51.0, 34.0, 12.0)
    return exif


def _segment(marker: int, body: bytes) -> bytes:
    return bytes((0xFF, marker)) + (len(body) + 2).to_bytes(2, "big") + body


def _pixels(data: bytes) -> bytes:
    with Image.open(io.BytesIO(data)) as image:
        return image.tobytes()


@pytest.mark.parametrize("progressive", [False, True])
def test_location_and_owner_are_removed_and_pixels_are_untouched(tmp_path, progressive):
    data = _jpeg(exif=_exif(), comment=SECRET.encode(), progressive=progressive)
    xmp = _segment(0xE1, b"http://ns.adobe.com/xap/1.0/\x00" + SECRET.encode())
    iptc = _segment(0xED, b"Photoshop 3.0\x00" + SECRET.encode())
    data = data[:2] + xmp + iptc + data[2:] + SECRET.encode()  # and bytes after the picture
    (tmp_path / "a.jpg").write_bytes(data)

    sent = read_jpeg(tmp_path / "a.jpg")

    assert SECRET.encode() not in sent
    with Image.open(io.BytesIO(sent)) as image:
        assert not image.getexif() and "comment" not in image.info
    assert sent.endswith(b"\xff\xd9")
    assert _pixels(sent) == _pixels(data)


def test_a_thumbnail_inside_the_header_is_removed():
    thumbnail = b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x01\x01" + b"THUMB-SECRET"
    data = _jpeg()
    data = data[:2] + _segment(0xE0, thumbnail) + data[2:]
    sent = strip_metadata(data)
    assert b"THUMB-SECRET" not in sent and _pixels(sent) == _pixels(data)


def test_a_rotated_photo_reaches_the_model_upright(tmp_path):
    (tmp_path / "a.jpg").write_bytes(_jpeg(exif=_exif(orientation=6)))  # turn 90 degrees
    sent = read_jpeg(tmp_path / "a.jpg")
    with Image.open(io.BytesIO(sent)) as image:
        assert image.size == (32, 48) and not image.getexif()
        red, _, blue = image.getpixel((16, 4))
        assert blue > 150 > red  # the left half is now the top half
    assert SECRET.encode() not in sent


@pytest.mark.parametrize("data", [b"not an image", b"\xff\xd8\xff\xe1\xff\xff", b"\xff\xd8"])
def test_a_file_that_cannot_be_followed_is_refused(data):
    with pytest.raises(ValueError):
        strip_metadata(data)
