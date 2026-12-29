"""Download the WTBD blade images (CC BY 4.0, doi:10.6084/m9.figshare.30210175).

The files go to data/raw/wtbd, which git ignores.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path, PurePosixPath
from urllib.request import urlopen

URL = "https://ndownloader.figshare.com/files/61029058"
MD5 = "14ad7e2cf7161b9100d1d70fb398b0cf"
PREFIX = "WT blade defect dataset/"
TARGET = Path(__file__).resolve().parents[1] / "data/raw/wtbd"
FOLDERS = {
    "JPEGImages": ("images", ".jpg"),
    "Annotations": ("annotations", ".xml"),
    "annotation_second_person": ("annotations_second", ".xml"),
}


def main() -> None:
    with urlopen(URL, timeout=600) as response:  # noqa: S310 - fixed https URL
        data = response.read()
    if hashlib.md5(data).hexdigest() != MD5:  # noqa: S324 - the publisher's checksum
        raise SystemExit("checksum mismatch: the file has changed")
    archive = zipfile.ZipFile(io.BytesIO(data))
    for folder, (out, suffix) in FOLDERS.items():
        directory = TARGET / out
        directory.mkdir(parents=True, exist_ok=True)
        for name in archive.namelist():
            if name.startswith(f"{PREFIX}{folder}/") and name.endswith(suffix):
                # Only the file name is used, so an entry cannot write outside the folder.
                (directory / PurePosixPath(name).name).write_bytes(archive.read(name))
    (TARGET / "split.csv").write_bytes(archive.read(f"{PREFIX}train_val_test_split.txt"))
    print(f"{len(list((TARGET / 'images').glob('*.jpg')))} images in {TARGET}")


if __name__ == "__main__":
    main()
