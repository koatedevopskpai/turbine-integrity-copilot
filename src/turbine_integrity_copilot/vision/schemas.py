"""The contract between the supervisor and the Vision Inspector."""

from __future__ import annotations

from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator

# The six classes of the WTBD dataset.
Defect = Literal["craze", "hide_craze", "crack", "corrosion", "surface_injure", "thunderstrike"]
DEFECTS: tuple[str, ...] = get_args(Defect)

# Shown to people, because the dataset's label names do not say what they mean.
MEANINGS = {
    "crack": "structural cracking, up to a broken or collapsed blade",
    "craze": "breakage or a hole in the blade skin",
    "hide_craze": "hairline crack or scratch",
    "surface_injure": "coating damage, such as peeled paint or chips",
    "corrosion": "erosion or pitting",
    "thunderstrike": "lightning damage",
}

IMAGE_ID = r"^[A-Za-z0-9_-]{1,64}$"
LOW_CONFIDENCE = 0.6


class Finding(BaseModel):
    """A closed vocabulary and a number: no free text from an image reaches another model."""

    model_config = ConfigDict(extra="forbid")

    defect: Defect
    confidence: float = Field(ge=0, le=1)


def one_per_defect(findings: list[Finding]) -> list[Finding]:
    """A defect listed twice is kept once, with its highest confidence."""
    best: dict[str, Finding] = {}
    for finding in findings:
        if finding.defect not in best or finding.confidence > best[finding.defect].confidence:
            best[finding.defect] = finding
    return list(best.values())


class VisionOutput(BaseModel):
    """What the vision model returns."""

    image_usable: bool
    findings: list[Finding] = Field(default_factory=list)

    _unique = field_validator("findings")(one_per_defect)


class InspectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_id: str = Field(pattern=IMAGE_ID)
    asset_id: str | None = Field(default=None, max_length=16)
    checklist: list[Defect] = Field(default_factory=lambda: list(DEFECTS), min_length=1)
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    # The caller's span, so the service's spans nest under it (W3C trace context).
    traceparent: str | None = Field(
        default=None, pattern=r"^00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$"
    )


class InspectResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_id: str = Field(pattern=IMAGE_ID)
    findings: list[Finding] = Field(max_length=len(DEFECTS) * 4)
    model: str = Field(max_length=100)
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")

    _unique = field_validator("findings")(one_per_defect)
