"""The contract between the supervisor and the Vision Inspector."""

from __future__ import annotations

from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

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


class VisionOutput(BaseModel):
    """What the vision model returns."""

    image_usable: bool
    findings: list[Finding] = Field(default_factory=list, max_length=len(DEFECTS))


class InspectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_id: str = Field(pattern=IMAGE_ID)
    asset_id: str | None = Field(default=None, max_length=16)
    checklist: list[Defect] = Field(default_factory=lambda: list(DEFECTS), min_length=1)
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")


class InspectResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_id: str = Field(pattern=IMAGE_ID)
    findings: list[Finding] = Field(max_length=len(DEFECTS))
    model: str = Field(max_length=100)
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")
