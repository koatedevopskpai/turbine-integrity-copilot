"""What the telemetry rule flags on each whole prediction period, beside the dataset's label.

Five datasets are far too few to measure detection, and the labels must not be used to tune.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from turbine_integrity_copilot.telemetry import HEALTH, get_sensor_window  # noqa: E402

# From wind farm A's event_info.csv.
LABELS = {
    "WT-01": "anomaly: gearbox failure",
    "WT-02": "normal",
    "WT-03": "anomaly: generator bearing failure",
    "WT-04": "normal",
    "WT-05": "normal",
}


def main() -> None:
    results = []
    for asset, label in LABELS.items():
        window = get_sensor_window(asset, start="2000-01-01")
        health = [f for f in window.features if f.signal in HEALTH]
        results.append(
            {
                "asset_id": asset,
                "label": label,
                "readings": window.readings,
                "compared": max(f.compared for f in health),
                "flagged": [f.signal for f in health if f.unusual],
            }
        )
    path = ROOT / "eval" / "telemetry_flags.json"
    path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
