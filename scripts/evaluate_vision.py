"""Score the Vision Inspector's model on the WTBD validation split (paid model calls).

The test split is held out: it needs --final-test and can be run only once.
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

from turbine_integrity_copilot.vision.images import read_jpeg  # noqa: E402
from turbine_integrity_copilot.vision.metrics import score  # noqa: E402
from turbine_integrity_copilot.vision.model import (  # noqa: E402
    DESCRIPTIONS,
    PROMPT,
    PROMPT_VERSION,
    GeminiVision,
)
from turbine_integrity_copilot.vision.schemas import DEFECTS  # noqa: E402

DATA = ROOT / "data/raw/wtbd"
# US dollars per million input and output tokens, non-global rates as planned on 2026-12-29.
PRICES = {"gemini-3.8-flash": (0.825, 4.125), "gemini-4-argon": (4.40, 22.0)}


def labels(folder: str, image_id: str) -> set[str]:
    tree = ET.parse(DATA / folder / f"{image_id}.xml")  # noqa: S314 - checksummed dataset
    return {o.findtext("name") for o in tree.getroot().findall("object")}


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["train", "val"], default="val")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--target", default="gemini-3.8-flash-vision")
    parser.add_argument("--out", default="eval/vision_results.json")
    parser.add_argument("--final-test", action="store_true", help="run the held-out split, once")
    args = parser.parse_args()
    if args.final_test:
        args.split, args.out = "test", "eval/vision_results_test.json"
        if (ROOT / args.out).exists():
            raise SystemExit("the test split has already been run")

    rows = (DATA / "split.csv").read_text().split()[1:]
    ids = [n.split(",")[0].removesuffix(".jpg") for n in rows if n.endswith(f",{args.split}")]
    model = GeminiVision(args.target)

    def run(image_id: str):
        try:
            output = model.inspect(read_jpeg(DATA / "images" / f"{image_id}.jpg"), list(DEFECTS))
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
        "prompt_version": PROMPT_VERSION,
        "descriptions": DESCRIPTIONS,
        "input_tokens": model.input_tokens,
        "output_tokens": model.output_tokens,
        "estimated_usd": round(
            (
                model.input_tokens * PRICES[model.name][0]
                + model.output_tokens * PRICES[model.name][1]
            )
            / 1_000_000,
            3,
        ),
        "split": args.split,
        "prompt": PROMPT,
        "errors": sum(o is None for _, o, _ in results),
        "unusable_rate": round(
            sum(o is not None and not o.image_usable for _, o, _ in results) / len(ids), 3
        ),
        "unusable": sum(o is not None and not o.image_usable for _, o, _ in results),
        "model_scores": score(truth, predicted),
        "second_annotator": score(truth, {i: labels("annotations_second", i) for i in ids}),
        "predictions": {
            i: sorted([f.defect, f.confidence] for f in o.findings) for i, o, _ in results if o
        },
    }
    (ROOT / args.out).write_text(
        json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps(
            {k: v for k, v in report.items() if k not in {"predictions", "prompt", "descriptions"}}
        )
    )


if __name__ == "__main__":
    main()
