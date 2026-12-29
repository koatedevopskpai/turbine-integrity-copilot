"""Sensor windows and anomaly features, calculated in code and never by a model.

Each reading is compared with the same turbine's fault-free history at a similar power output.
A flag means a fixed rule triggered, not that there is a fault; no flag does not mean healthy.
The thresholds were set before the data was scored and have not been tuned.
"""

from __future__ import annotations

import csv
import json
import statistics
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path

from pydantic import BaseModel

from .config import REPO_ROOT

DIRECTORY = REPO_ROOT / "data" / "telemetry"

# name -> (CARE wind farm A column, unit). Conditions describe the weather and load.
CONDITIONS = {
    "ambient_temperature": ("sensor_0_avg", "°C"),
    "wind_speed": ("wind_speed_3_avg", "m/s"),
    "power": ("power_30_avg", "fraction of rated"),
    "rotor_speed": ("sensor_52_avg", "rpm"),
}
HEALTH = {
    "gearbox_bearing_temperature": ("sensor_11_avg", "°C"),
    "gearbox_oil_temperature": ("sensor_12_avg", "°C"),
    "generator_bearing_de_temperature": ("sensor_13_avg", "°C"),
    "generator_bearing_nde_temperature": ("sensor_14_avg", "°C"),
    "generator_winding_temperature": ("sensor_15_avg", "°C"),
    "transformer_temperature": ("sensor_38_avg", "°C"),
    "hydraulic_oil_temperature": ("sensor_41_avg", "°C"),
}
SIGNALS = CONDITIONS | HEALTH

PRODUCING = ("0", "2")  # normal operation and idling
BINS = 10
MIN_BASELINE = 30  # readings before a power bin's baseline is used
MIN_POINTS = 12  # comparable readings, two hours, before anything is assessed
UNUSUAL_MEAN_Z = 2.0
FAR_Z = 3.0
UNUSUAL_SHARE = 0.2
MAX_SERIES = 48
DEFAULT_WINDOW = timedelta(days=7)


def power_bin(power: float) -> str:
    return str(min(BINS - 1, max(0, int(power * BINS))))


class Features(BaseModel):
    signal: str
    unit: str
    readings: int
    mean: float | None = None
    minimum: float | None = None
    maximum: float | None = None
    # Compared with fault-free history; None where it cannot be assessed.
    compared: int = 0
    mean_z: float | None = None
    share_far: float | None = None
    unusual: bool | None = None


class Point(BaseModel):
    time: str
    values: dict[str, float]


class SensorWindow(BaseModel):
    asset_id: str
    start: str
    end: str
    readings: int
    features: list[Features]
    series: list[Point]
    notes: list[str]


class NoTelemetry(ValueError):
    """There is no data for the asset or the period asked for."""


@cache
def _load(directory: Path, asset_id: str) -> tuple[list[dict], dict]:
    path = directory / f"{asset_id}.csv"
    if not path.is_file():
        raise NoTelemetry(f"no telemetry for {asset_id}")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["time"] = datetime.fromisoformat(row["time"])
    baseline = json.loads((directory / "baseline.json").read_text(encoding="utf-8"))
    return rows, baseline[asset_id]


def _features(name: str, rows: list[dict], baseline: dict) -> Features:
    values = [float(r[name]) for r in rows if r[name]]
    found = Features(signal=name, unit=SIGNALS[name][1], readings=len(values))
    if values:
        found.mean = round(statistics.fmean(values), 2)
        found.minimum, found.maximum = round(min(values), 2), round(max(values), 2)
    if name not in HEALTH:
        return found
    scores = []
    for row in rows:
        if row["status"] not in PRODUCING or not row[name] or not row["power"]:
            continue
        expected = baseline.get(name, {}).get(power_bin(float(row["power"])))
        if expected:
            scores.append((float(row[name]) - expected[0]) / expected[1])
    found.compared = len(scores)
    if len(scores) >= MIN_POINTS:
        found.mean_z = round(statistics.fmean(scores), 2)
        found.share_far = round(sum(abs(s) > FAR_Z for s in scores) / len(scores), 3)
        found.unusual = abs(found.mean_z) >= UNUSUAL_MEAN_Z or found.share_far >= UNUSUAL_SHARE
    return found


def _series(rows: list[dict], signals: list[str]) -> list[Point]:
    """At most MAX_SERIES averaged points, so a long window stays small."""
    step = -(-len(rows) // MAX_SERIES)
    points = []
    for i in range(0, len(rows), step):
        chunk = rows[i : i + step]
        read = {s: [float(r[s]) for r in chunk if r[s]] for s in signals}
        values = {s: round(statistics.fmean(v), 2) for s, v in read.items() if v}
        points.append(Point(time=chunk[0]["time"].isoformat(), values=values))
    return points


def get_sensor_window(
    asset_id: str,
    signals: list[str] | None = None,
    start: str | None = None,
    end: str | None = None,
    *,
    directory: Path = DIRECTORY,
) -> SensorWindow:
    """Readings and features for one turbine. Without dates, the last seven days of data.

    Times are the dataset's anonymised ones; a date without a time starts at midnight.
    """
    chosen = list(dict.fromkeys(signals or SIGNALS))
    if unknown := [s for s in chosen if s not in SIGNALS]:
        raise ValueError(f"unknown signals: {', '.join(unknown)}")
    rows, baseline = _load(directory, asset_id)
    until = datetime.fromisoformat(end) if end else rows[-1]["time"]
    since = datetime.fromisoformat(start) if start else until - DEFAULT_WINDOW
    if since > until:
        raise ValueError("start is after end")
    window = [r for r in rows if since <= r["time"] <= until]
    if not window:
        raise NoTelemetry(
            f"{asset_id} has data from {rows[0]['time']:%Y-%m-%d} to {rows[-1]['time']:%Y-%m-%d}"
        )
    return SensorWindow(
        asset_id=asset_id,
        start=window[0]["time"].isoformat(),
        end=window[-1]["time"].isoformat(),
        readings=len(window),
        features=[_features(s, window, baseline) for s in chosen],
        series=_series(window, chosen),
        notes=[
            "Public data from a different turbine, paired with this fictional asset.",
            "Timestamps are anonymised.",
            "A flag is a fixed rule, not a diagnosis; no flag does not mean healthy.",
        ],
    )
