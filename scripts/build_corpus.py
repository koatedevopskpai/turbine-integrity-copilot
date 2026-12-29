"""Download the pinned documents, verify them and write data/corpus/chunks.jsonl.

uv run python scripts/build_corpus.py          # verify against pinned checksums
uv run python scripts/build_corpus.py --pin    # record checksums for new sources
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import sys
import time
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from turbine_integrity_copilot.corpus import extract  # noqa: E402

MANIFEST = ROOT / "corpus" / "sources.toml"
RAW = ROOT / "data" / "raw" / "documents"
OUTPUT = ROOT / "data" / "corpus" / "chunks.jsonl"
USER_AGENT = "turbine-integrity-copilot corpus builder"
ATTEMPTS = 8


def fetch(url: str) -> bytes:
    """GET a URL, resuming with a Range request if the connection drops part-way."""
    data = b""
    for attempt in range(1, ATTEMPTS + 1):
        headers = {"User-Agent": USER_AGENT}
        if data:
            headers["Range"] = f"bytes={len(data)}-"
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=120) as response:
                if response.status != 206:
                    data = b""
                return data + response.read()
        except http.client.IncompleteRead as exc:
            data += exc.partial
        except (OSError, http.client.HTTPException):
            if attempt == ATTEMPTS:
                raise
        time.sleep(attempt)
    raise RuntimeError(f"download incomplete after {ATTEMPTS} attempts: {url}")


def download(source: dict) -> bytes:
    path = RAW / f"{source['id']}.{'xml' if source['format'] == 'jats' else 'pdf'}"
    if not path.exists():
        data = fetch(source["url"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return path.read_bytes()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pin", action="store_true", help="write missing checksums to the manifest"
    )
    args = parser.parse_args()

    manifest = MANIFEST.read_text(encoding="utf-8")
    records = []
    for source in tomllib.loads(manifest)["source"]:
        data = download(source)
        digest = hashlib.sha256(data).hexdigest()
        if not source["sha256"] and args.pin:
            marker = f'id = "{source["id"]}"\nsha256 = ""'
            manifest = manifest.replace(marker, f'id = "{source["id"]}"\nsha256 = "{digest}"')
        elif digest != source["sha256"]:
            print(f"checksum mismatch for {source['id']}: {digest}", file=sys.stderr)
            return 1
        if source["format"] == "jats":
            passages = extract.jats_passages(data)
        else:
            passages = extract.pdf_passages(data, source.get("skip_pages", 0))
        if not passages:
            print(f"no text extracted from {source['id']}", file=sys.stderr)
            return 1
        for index, (locator, text) in enumerate(passages):
            records.append(
                {
                    "chunk_id": f"{source['id']}#{index:03d}",
                    "doc_id": source["id"],
                    "collection": "documents",
                    "doc_type": source["doc_type"],
                    "topic": source["topic"],
                    "title": source["title"],
                    "locator": locator,
                    "licence": source["licence"],
                    "text": text,
                }
            )
        print(f"{source['id']}: {len(passages)} passages")

    if args.pin:
        MANIFEST.write_text(manifest, encoding="utf-8", newline="\n")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    lines = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
    OUTPUT.write_text(lines, encoding="utf-8", newline="\n")
    attribution = [
        "# Attribution",
        "",
        "`chunks.jsonl` holds text extracted from the documents below. Changes made: text only",
        "(no images), reference lists removed where detected, whitespace normalised and split",
        "into overlapping passages. `work_orders.jsonl` is synthetic.",
        "",
    ] + [
        f"- **{s['id']}**: {s['attribution']} [Source]({s['url']}), [licence]({s['licence_url']})."
        for s in tomllib.loads(manifest)["source"]
    ]
    OUTPUT.with_name("ATTRIBUTION.md").write_text(
        "\n".join(attribution) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"total: {len(records)} passages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
