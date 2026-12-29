"""Score the Vision Inspector's model on the WTBD validation split (paid model calls).

The test split is held out and this script cannot select it.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dotenv import load_dotenv  # noqa: E402

from turbine_integrity_copilot.vision.metrics import score  # noqa: E402
from turbine_integrity_copilot.vision.model import PROMPT, GeminiVision  # noqa: E402
from turbine_integrity_copilot.vision.schemas import DEFECTS  # noqa: E402

DATA = ROOT / "data/raw/wtbd"


def labels(folder: str, image_id: str) -> set[str]:
    tree = ET.parse(DATA / folder / f"{image_id}.xml")  # noqa: S314 - checksummed dataset
    return {o.findtext("name") for o in tree.getroot().findall("object")}


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["train", "val"], default="val")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--target", default="gemini-3.8-flash-vision")
    args = parser.parse_args()

    rows = (DATA / "split.csv").read_text().split()[1:]
    ids = [n.split(",")[0].removesuffix(".jpg") for n in rows if n.endswith(f",{args.split}")]
    model = GeminiVision(args.target)

    def run(image_id: str):
        try:
            output = model.inspect(
                (DATA / "images" / f"{image_id}.jpg").read_bytes(), list(DEFECTS)
            )
        except Exception as exc:  # noqa: BLE001 - count failures, do not hide them
            return image_id, None, type(exc).__name__
        return image_id, output, None

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(run, ids))

    truth = {i: labels("annotations", i) for i in ids}
    predicted = {i: {f.defect for f in o.findings} for i, o, _ in results if o and o.image_usable}
    report = {
        "date": datetime.now(UTC).date().isoformat(),
        "code_version": subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "model": model.name,
        "split": args.split,
        "prompt": PROMPT,
        "errors": sum(o is None for _, o, _ in results),
        "unusable": sum(o is not None and not o.image_usable for _, o, _ in results),
        "model_scores": score(truth, predicted),
        "second_annotator": score(truth, {i: labels("annotations_second", i) for i in ids}),
        "predictions": {
            i: sorted([f.defect, f.confidence] for f in o.findings) for i, o, _ in results if o
        },
    }
    (ROOT / "eval/vision_results.json").write_text(
        json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({k: v for k, v in report.items() if k not in {"predictions", "prompt"}}))


if __name__ == "__main__":
    main()
