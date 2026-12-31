"""Fetch a few CARE to Compare files (CC BY-SA 4.0) without downloading the 5.5 GB archive.

    uv run python scripts/download_care.py --list
    uv run python scripts/download_care.py

The files go to data/raw/care, which git ignores. Source: https://doi.org/10.5281/zenodo.15846963
"""

from __future__ import annotations

import argparse
import hashlib
import io
import sys
import zipfile
from pathlib import Path

import httpx

URL = "https://zenodo.org/api/records/15846963/files/CARE_To_Compare.zip/content"
TARGET = Path(__file__).resolve().parents[1] / "data/raw/care"
BLOCK = 1 << 20

# SHA-256 of each file used, taken from the copies downloaded for this project. The script reads
# parts of the archive, so the publisher's checksum of the whole archive cannot be checked.
SHA256 = {
    "README.md": ("0bc9fa689cb28a6fa1439d15047f7f6b77beca53614a304bc86494f8dd6b9456"),
    "Wind Farm A/datasets/0.csv": (
        "f0a8365b2b60845b9ad78cf4deb167a2da500abef66199a55c381e8fff2bb26b"
    ),
    "Wind Farm A/datasets/25.csv": (
        "f09afa3bfea796bb2bb52058830981554734a2a2b6085e3415f20d67b91defc6"
    ),
    "Wind Farm A/datasets/3.csv": (
        "af3e8a8b9907183edecb763f60b1a5a79bb437228cbaa158be0a6dde24e93910"
    ),
    "Wind Farm A/datasets/38.csv": (
        "085324d3dffe3fa12d37a2d95b71d439d8ba7085839dca644192b2b4ee360775"
    ),
    "Wind Farm A/datasets/72.csv": (
        "18964bc4ff606b77e7313427df81080d5651dfd6a9dd619be7657947ab42600f"
    ),
    "Wind Farm A/event_info.csv": (
        "9254667b70d73e8eb23e7143ad56f1c280ba020c8b3d9289ad56fcaa59270aa5"
    ),
    "Wind Farm A/feature_description.csv": (
        "8834c8481585d133fc37ea70033fbdb4c64e5cd1e5d7f7257ca97a1e229ee921"
    ),
}


def verified(name: str, data: bytes) -> bytes:
    """The file, or SystemExit if it has no pinned checksum or does not match it."""
    key = Path(name).relative_to(Path(name).parts[0]).as_posix()
    if key not in SHA256:
        raise SystemExit(f"no pinned checksum for {key}: add one before using this file")
    if hashlib.sha256(data).hexdigest() != SHA256[key]:
        raise SystemExit(f"checksum mismatch for {key}: the file has changed")
    return data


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
                path.write_bytes(verified(name, archive.read(name)))
                print("saved", path.relative_to(TARGET))
    return 0


if __name__ == "__main__":
    sys.exit(main())
