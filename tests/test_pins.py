"""Images, actions and downloads are pinned to exact content (LLM04)."""

from __future__ import annotations

import importlib.util
import re

import pytest

from turbine_integrity_copilot.config import REPO_ROOT

DOCKERFILES = ("Dockerfile.mcp", "Dockerfile.vision", "Dockerfile.workflow")


def _text(name: str) -> str:
    return (REPO_ROOT / name).read_text(encoding="utf-8")


def test_every_container_image_is_pinned_by_digest():
    images = [
        line.split()[1]
        for name in DOCKERFILES
        for line in _text(name).splitlines()
        if line.startswith("FROM ")
    ]
    for name in ("compose.observability.yaml", "compose.postgres.yaml"):
        images += re.findall(r"^\s*image:\s*(\S+)", _text(name), re.M)
    images += re.findall(r"^\s*image:\s*(\S+)", _text(".github/workflows/ci.yml"), re.M)
    assert len(images) == 6
    assert all(re.search(r"@sha256:[0-9a-f]{64}$", image) for image in images)


def test_uv_is_pinned_in_the_images():
    for name in DOCKERFILES:
        assert "pip install --no-cache-dir uv==" in _text(name)


def test_every_ci_action_is_pinned_to_a_commit():
    workflows = sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml"))
    assert len(workflows) == 2
    used = [a for w in workflows for a in re.findall(r"uses:\s*(\S+)", w.read_text("utf-8"))]
    assert used and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", action) for action in used)


def test_a_telemetry_file_must_match_its_pinned_checksum():
    spec = importlib.util.spec_from_file_location("care", REPO_ROOT / "scripts/download_care.py")
    care = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(care)
    assert len(care.SHA256) == 8
    name = "CARE_To_Compare/" + next(iter(care.SHA256))
    with pytest.raises(SystemExit, match="mismatch"):
        care.verified(name, b"changed")
    with pytest.raises(SystemExit, match="no pinned checksum"):
        care.verified("CARE_To_Compare/Wind Farm B/datasets/1.csv", b"")


def test_the_scanner_is_checked_before_it_runs():
    text = _text(".github/workflows/images.yml")
    assert re.search(r"GRYPE_SHA256: [0-9a-f]{64}", text) and "sha256sum -c" in text
    assert text.index("sha256sum -c") < text.index("tar -xzf")
    assert "--only-fixed --fail-on high" in text
