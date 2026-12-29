"""Turn a downloaded PDF or JATS XML article into (locator, text) passages."""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET

CHUNK_WORDS = 180
OVERLAP_WORDS = 30
EMAIL = re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+")


def clean(text: str) -> str:
    text = text.replace("\u00ad", "").replace("\ufb01", "fi").replace("\ufb02", "fl")
    text = re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", text)
    # Author and contact addresses are not needed for retrieval.
    text = EMAIL.sub("[email removed]", text)
    return re.sub(r"\s+", " ", text).strip()


def chunk(text: str, size: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS) -> list[str]:
    words = text.split()
    if not words:
        return []
    step = size - overlap
    return [" ".join(words[i : i + size]) for i in range(0, max(len(words) - overlap, 1), step)]


def pdf_passages(data: bytes, skip_pages: int = 0) -> list[tuple[str, str]]:
    """`skip_pages` drops repository cover sheets; page numbers then count from the article."""
    import pypdf

    passages: list[tuple[str, str]] = []
    for number, page in enumerate(pypdf.PdfReader(io.BytesIO(data)).pages[skip_pages:], start=1):
        text = page.extract_text() or ""
        # A research article's reference list is noise for retrieval.
        match = re.search(r"\n\s*References\s*\n", text)
        text = clean(text[: match.start()] if match else text)
        passages.extend((f"page {number}", part) for part in chunk(text))
        if match:
            break
    return passages


def jats_metadata(data: bytes) -> dict[str, str]:
    front = ET.fromstring(data).find("front")

    def joined(element) -> str:
        return clean("".join(element.itertext())) if element is not None else ""

    authors = [joined(name.find("surname")) for name in front.iter("name")]
    lead = f"{authors[0]} et al." if len(authors) > 1 else "".join(authors)
    title = joined(front.find(".//article-title"))
    journal = joined(front.find(".//journal-title"))
    year = joined(front.find(".//pub-date/year"))
    licence = front.find(".//license")
    licence_text = ET.tostring(licence, encoding="unicode") if licence is not None else ""
    return {
        "title": title,
        "publisher": journal,
        "attribution": f"{lead} ({year}). {title}. {journal}. CC BY 4.0.",
        "licence_text": licence_text,
    }


def jats_passages(data: bytes) -> list[tuple[str, str]]:
    root = ET.fromstring(data)
    passages: list[tuple[str, str]] = []

    def walk(section, heading: str) -> None:
        title = section.find("title")
        if title is not None:
            heading = clean("".join(title.itertext()))
        text = clean(" ".join("".join(p.itertext()) for p in section.findall("p")))
        passages.extend((heading, part) for part in chunk(text))
        for child in section.findall("sec"):
            walk(child, heading)

    abstract = root.find("front//abstract")
    if abstract is not None:
        text = clean(" ".join("".join(p.itertext()) for p in abstract.iter("p")))
        passages.extend(("Abstract", part) for part in chunk(text))
    body = root.find("body")
    if body is not None:
        walk(body, "Body")
    return passages
