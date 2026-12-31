"""Each ignored advisory rests on a claim about this code. These tests hold the claims."""

from __future__ import annotations

from turbine_integrity_copilot.config import REPO_ROOT


def test_the_code_does_not_use_imagemath():
    """GHSA-rr9w-vmjp-9cg9 needs Pillow's ImageMath. See docs/dependency-audit.md."""
    files = [*(REPO_ROOT / "src").rglob("*.py"), *(REPO_ROOT / "scripts").rglob("*.py")]
    assert files and not [f.name for f in files if "ImageMath" in f.read_text("utf-8")]


def test_only_the_image_loader_opens_images_in_the_application():
    """It tries the JPEG decoder alone, so other Pillow decoders never see a user's file."""
    opening = [
        f.name
        for f in (REPO_ROOT / "src").rglob("*.py")
        if "Image.open(" in f.read_text(encoding="utf-8")
    ]
    assert opening == ["images.py"]
    loader = REPO_ROOT / "src" / "turbine_integrity_copilot" / "vision" / "images.py"
    text = loader.read_text(encoding="utf-8")
    assert text.count("Image.open(") == 1 and 'formats=("JPEG",)' in text
