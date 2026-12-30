"""Finds a quoted phrase in its passage and returns the source's own whole sentences.

A fragment can reverse a meaning ("never ... energised"), so a quote is always widened to
the sentences it touches, and a list item keeps the line that introduces it. What is shown
to the user is taken from the source, never from the model.
"""

from __future__ import annotations

import re

MIN_WORDS = 3
# A page number that PDF extraction left after a full stop. It is not part of the sentence.
PAGE_NUMBER = r"(?<=[.!?]) \d{1,3}(?= |$)(?! [a-z])"
BULLETS = "\u25a0\u2022\u25aa"
BOUNDARY = re.compile(rf"(?<=[.!?])\s+(?=[A-Z\u2018\u201c\"(\[])|(?=[{BULLETS}])")
# A page heading left at the start of a passage, such as "isolation 49 ", before a word that
# is only capitalised when it starts a sentence. Narrow on purpose: a sentence really cut in
# half must stay rejected.
HEADING = re.compile(
    r"^(?:[a-z][a-z'-]* ){1,3}(?:\d{1,3} )?(?=(?:If|For|When|Where|Before|You|Make)\b)"
)
CURLY = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


def _normalise(text: str) -> str:
    text = text.translate(CURLY).lower()
    text = re.sub(rf"[{BULLETS}]", " ", text)
    return " ".join(text.split())


def _units(passage: str) -> list[str]:
    text = re.sub(PAGE_NUMBER, "", " ".join(passage.split()))
    return [u.strip() for u in BOUNDARY.split(text) if u and u.strip()]


def _cut_off(units: list[str], index: int) -> bool:
    """True for a sentence that the edge of a passage may have split."""
    unit = units[index]
    starts_mid = index == 0 and unit[0].islower()
    ends_mid = index == len(units) - 1 and unit[-1] not in ".;:!?)\"'\u2019\u201d"
    return starts_mid or ends_mid


def _without_page_numbers(quote: str) -> str:
    """A quote copied with the page numbers that are dropped from the passage."""
    text = re.sub(r"^\d{1,3} (?=[A-Z])", "", " ".join(quote.split()))
    return re.sub(PAGE_NUMBER, "", text)


def resolve(quote: str, passage: str, *, whole: bool = False) -> str | None:
    """The source text holding `quote`, or None if it cannot be shown.

    `whole` returns the entire passage, for short records that only make sense together.
    """
    return explain(quote, passage, whole=whole)[0]


def explain(quote: str, passage: str, *, whole: bool = False) -> tuple[str | None, str | None]:
    """As `resolve`, with the reason when there is nothing to show."""
    needle = _normalise(quote).strip(" .;:,")
    plain_quote = _normalise(_without_page_numbers(quote)).strip(" .;:,")
    if len(needle.split()) < MIN_WORDS:
        return None, "quote_too_short"
    units = _units(passage)
    plain = [_normalise(u) for u in units]
    source = " ".join(plain)
    # As written first, so a number that is part of the sentence still has to match.
    match = re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", source) or (
        len(plain_quote.split()) >= MIN_WORDS
        and re.search(rf"(?<!\w){re.escape(plain_quote)}(?!\w)", source)
    )
    if not match:
        return None, "quote_not_verbatim"
    if whole:
        return " ".join(units), None
    chosen, offset = [], 0
    for index, unit in enumerate(plain):
        if offset < match.end() and offset + len(unit) > match.start():
            chosen.append(index)
        offset += len(unit) + 1
    if 0 in chosen:
        units[0] = HEADING.sub("", units[0])
    if any(_cut_off(units, i) for i in chosen):
        return None, "quote_sentence_cut_off"
    if units[chosen[0]][0] in BULLETS:
        lead = next((i for i in range(chosen[0] - 1, -1, -1) if units[i][0] not in BULLETS), None)
        if lead is None:
            # The line that introduces this list is in another passage.
            return None, "quote_list_introduction_missing"
        if units[lead].endswith(":"):
            chosen.insert(0, lead)
    return " ".join(units[i] for i in chosen), None
