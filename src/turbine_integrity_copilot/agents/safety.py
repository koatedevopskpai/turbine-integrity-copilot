"""Safety rules as plain code. A model may add hazards but can never remove one.

Each rule cites the guidance it paraphrases by document and quoted phrase.
These are general UK guidance points, not a turbine manufacturer's procedure.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    hazard: str
    constraint: str
    doc_id: str
    quote: str


RULES = (
    Rule(
        "work_at_height",
        "Avoid work at height where reasonably practicable; otherwise prevent or minimise falls.",
        "hse-indg401",
        "avoid work at height where it is reasonably practicable to do so",
    ),
    Rule(
        "confined_space",
        "Do not enter a confined space until adequate emergency arrangements are in place.",
        "hse-indg258",
        "adequate emergency arrangements before the work starts",
    ),
    Rule(
        "electrical",
        "Isolate, then prove the equipment dead before working on it.",
        "hse-hsg85",
        "check that the parts to be worked on or near really are dead",
    ),
    Rule(
        "lone_working",
        "Assess the risks and keep in contact with anyone working alone.",
        "hse-indg73",
        "pre-agreed intervals of regular contact",
    ),
)

# Deliberately broad: a false positive adds a reminder, a false negative loses one.
KEYWORDS = {
    # Yaw, pitch, gearbox and wind-sensor work is done in the nacelle or hub.
    "work_at_height": r"\b(blades?|tower|nacelle|hub|rope access|ladder|climb\w*|height|roof|"
    r"yaw|pitch|gearbox|anemometer|wind vane)\b",
    "confined_space": r"\b(confined|blade root|inside (the |a )?(blade|hub|tower)|tank|vessel)\b",
    "electrical": r"\b(electric\w*|converter|transformer|generator|cabinet|switchgear|voltage|"
    r"breaker|cables?|battery|batteries|slip ring)\b",
    "lone_working": r"\b(alone|lone|solo|by (him|her|them)self|on (my|his|her|their) own)\b",
}


def hazards_in(text: str) -> set[str]:
    return {hazard for hazard, pattern in KEYWORDS.items() if re.search(pattern, text, re.I)}


def rules_for(hazards: set[str]) -> list[Rule]:
    return [rule for rule in RULES if rule.hazard in hazards]
