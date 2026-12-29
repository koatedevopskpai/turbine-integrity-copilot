"""What to do about inspection findings. Set by code, never by a model.

A mock rule for this demonstration: no competent engineer has approved it.
"""

from __future__ import annotations

from collections.abc import Iterable

PERSON_MUST_INSPECT = "person must inspect"
# Highest severity first.
LEVELS = ("urgent review", "closer inspection", "planned maintenance")
ACTIONS = {
    "crack": "urgent review",
    "craze": "urgent review",
    "thunderstrike": "urgent review",
    "hide_craze": "closer inspection",
    "surface_injure": "planned maintenance",
    "corrosion": "planned maintenance",
}


def suggested_action(status: str, defects: Iterable[str]) -> str:
    """The most severe action for the findings. No findings never means a sound blade."""
    # A label without a rule is treated as the most severe.
    found = {ACTIONS.get(d, LEVELS[0]) for d in defects}
    if status != "completed" or not found:
        return PERSON_MUST_INSPECT
    return min(found, key=LEVELS.index)
