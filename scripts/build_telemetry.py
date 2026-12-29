"""Cut the committed telemetry from CARE to Compare wind farm A (CC BY-SA 4.0).

    uv run python scripts/download_care.py <the files listed in SOURCES>
    uv run python scripts/build_telemetry.py

Each fictional asset gets one dataset: its prediction period as readings, and a baseline from
the fault-free rows of its training period. The event labels are not copied.
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from turbine_integrity_copilot.telemetry import (  # noqa: E402
    DIRECTORY,
    HEALTH,
    MIN_BASELINE,
    PRODUCING,
    SIGNALS,
    power_bin,
)

RAW = ROOT / "data" / "raw" / "care" / "Wind Farm A" / "datasets"
# Fictional asset -> CARE event dataset. One each: timelines are not comparable across datasets.
SOURCES = {"WT-01": 72, "WT-02": 25, "WT-03": 0, "WT-04": 3, "WT-05": 38}


def main() -> None:
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    baselines = {}
    for asset, event in SOURCES.items():
        with (RAW / f"{event}.csv").open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter=";"))
        power = SIGNALS["power"][0]
        history: dict[tuple[str, str], list[float]] = {}
        for row in rows:
            usable = row["train_test"] == "train" and row["status_type_id"] in PRODUCING
            if usable and row[power]:
                for name, (column, _) in HEALTH.items():
                    if row[column]:
                        key = (name, power_bin(float(row[power])))
                        history.setdefault(key, []).append(float(row[column]))
        baseline: dict[str, dict] = {}
        for (name, bin_), values in sorted(history.items()):
            if len(values) >= MIN_BASELINE and (spread := statistics.stdev(values)) > 0:
                mean = statistics.fmean(values)
                baseline.setdefault(name, {})[bin_] = [round(mean, 3), round(spread, 3)]
        baselines[asset] = baseline
        window = [r for r in rows if r["train_test"] == "prediction"]
        with (DIRECTORY / f"{asset}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["time", "status", *SIGNALS])
            for r in window:
                # A missing reading stays blank; nothing is filled in.
                columns = [column for column, _ in SIGNALS.values()]
                values = [f"{float(r[c]):.4g}" if r[c] else "" for c in columns]
                writer.writerow([r["time_stamp"], r["status_type_id"], *values])
        print(asset, "readings", len(window))
    (DIRECTORY / "baseline.json").write_text(
        json.dumps(baselines, indent=1) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
