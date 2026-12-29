"""A code check that every number in a claim appears in the passages it cites.

It only checks that the number is present, not that it has the same unit or meaning, and it
does not read numbers above twelve written as words.
"""

from __future__ import annotations

import re

WORDS = "two three four five six seven eight nine ten eleven twelve".split()
# Asset, record and passage identifiers are names, not measurements.
IDENTIFIER = re.compile(r"\b(?:WT|WO|INC)-\d+\b|\b[a-z][a-z0-9-]*#\d+\b")
NUMBER = re.compile(r"\d+(?:\.\d+)?")


def figures(text: str) -> set[str]:
    text = IDENTIFIER.sub(" ", text)
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    for value, word in enumerate(WORDS, start=2):
        text = re.sub(rf"\b{word}\b", str(value), text, flags=re.I)
    return {n.rstrip("0").rstrip(".") if "." in n else n for n in NUMBER.findall(text)}


def unsupported_figures(claim: str, sources: list[str]) -> set[str]:
    return figures(claim) - figures(" ".join(sources))
