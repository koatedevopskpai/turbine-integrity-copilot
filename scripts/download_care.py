"""Fetch a few CARE to Compare files (CC BY-SA 4.0) without downloading the 5.5 GB archive.

    uv run python scripts/download_care.py --list
    uv run python scripts/download_care.py

The files go to data/raw/care, which git ignores. Source: https://doi.org/10.5281/zenodo.15846963
"""

from __future__ import annotations

import argparse
import io
import sys
import zipfile
from pathlib import Path

import httpx

URL = "https://zenodo.org/api/records/15846963/files/CARE_To_Compare.zip/content"
TARGET = Path(__file__).resolve().parents[1] / "data/raw/care"
BLOCK = 1 << 20


class RemoteFile(io.RawIOBase):
    """The archive as a seekable file, read with HTTP range requests."""

    def __init__(self, client: httpx.Client) -> None:
        self._client, self._position, self._blocks = client, 0, {}
        first = client.get(URL, headers={"Range": "bytes=0-0"})
        first.raise_for_status()
        self.size = int(first.headers["content-range"].rsplit("/", 1)[1])

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._position

    def seek(self, offset: int, whence: int = 0) -> int:
        self._position = offset + (0, self._position, self.size)[whence]
        return self._position

    def _block(self, number: int) -> bytes:
        if number not in self._blocks:
            last = min(self.size, (number + 1) * BLOCK) - 1
            reply = self._client.get(URL, headers={"Range": f"bytes={number * BLOCK}-{last}"})
            if reply.status_code != 206:
                raise RuntimeError(f"range request failed: {reply.status_code}")
            if len(self._blocks) >= 8:
                self._blocks.pop(next(iter(self._blocks)))
            self._blocks[number] = reply.content
        return self._blocks[number]

    def readinto(self, buffer) -> int:
        wanted = min(len(buffer), self.size - self._position)
        done = 0
        while done < wanted:
            number, offset = divmod(self._position, BLOCK)
            piece = self._block(number)[offset : offset + wanted - done]
            buffer[done : done + len(piece)] = piece
            done += len(piece)
            self._position += len(piece)
        return done


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="show the archive's files")
    parser.add_argument("names", nargs="*", help="member names to fetch")
    args = parser.parse_args()

    with httpx.Client(
        timeout=120, follow_redirects=True, transport=httpx.HTTPTransport(retries=3)
    ) as client:
        with zipfile.ZipFile(RemoteFile(client)) as archive:
            if args.list:
                for info in archive.infolist():
                    print(f"{info.file_size:>12} {info.compress_size:>12} {info.filename}")
                return 0
            for name in args.names:
                path = TARGET / Path(name).relative_to(Path(name).parts[0])
                if ".." in path.parts:
                    raise SystemExit(f"unsafe name: {name}")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.read(name))
                print("saved", path.relative_to(TARGET))
    return 0


if __name__ == "__main__":
    sys.exit(main())
