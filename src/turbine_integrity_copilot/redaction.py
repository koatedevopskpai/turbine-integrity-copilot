"""Removes personal data from text a person types, before it is stored or sent to a model.

Only structured identifiers are found: email addresses, phone numbers, UK National Insurance
numbers and UK postcodes. Names, street addresses and descriptions of people are not.
Retrieved documents are not redacted: quotes are checked word for word against them.
"""

from __future__ import annotations

import re

PATTERNS = (
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    (
        "NI number",
        re.compile(
            r"\b[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z] ?\d{2} ?\d{2} ?\d{2} ?[A-D]\b", re.IGNORECASE
        ),
    ),
    # A UK number starting 0 or +44, or another country's starting +. Dates, work order
    # numbers and measurements do not start that way or are too short.
    (
        "phone",
        re.compile(
            r"(?<![\w.,/-])"
            r"(?:(?:\+44[ -]?(?:\(0\)[ -]?)?|\(?0)\d(?:\)?[ -]?\d){8,9}"
            r"|\+[1-9]\d{0,2}(?:[ -]?\d){7,12})"
            r"(?![\w])"
        ),
    ),
    # Capitals only: in lower case, ordinary text such as "m8 2nd" would match.
    ("postcode", re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]? ?\d[ABD-HJLNP-UW-Z]{2}\b")),
)


def redact(text: str) -> tuple[str, dict[str, int]]:
    """The text with each identifier replaced by its kind, and how many of each were found."""
    found: dict[str, int] = {}
    for kind, pattern in PATTERNS:
        text, count = pattern.subn(f"[{kind}]", text)
        if count:
            found[kind] = count
    return text, found


def prepare(request: dict) -> dict:
    """A new request, safe to hand to the graph. The graph saves its input, so do this first."""
    question, found = redact(request["question"])
    return request | {"question": question, "redactions": found or None}
