"""Features on made-up windows with known answers, and the committed data's shape."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta

import pytest

from turbine_integrity_copilot.telemetry import (
    HEALTH,
    MAX_SERIES,
    SIGNALS,
    NoTelemetry,
    get_sensor_window,
)

SIGNAL = "gearbox_oil_temperature"


def _make(directory, oil: list, status: str = "0"):
    """Readings every ten minutes at half power; the baseline there is 50 with spread 2."""
    with (directory / "WT-01.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time", "status", *SIGNALS])
        for i, value in enumerate(oil):
            row = dict.fromkeys(SIGNALS, "1") | {"power": "0.55", SIGNAL: value}
            time = datetime(2023, 1, 1) + timedelta(minutes=10 * i)
            writer.writerow([time.isoformat(sep=" "), status, *row.values()])
    baseline = {"WT-01": {SIGNAL: {"5": [50.0, 2.0]}}}
    (directory / "baseline.json").write_text(json.dumps(baseline), encoding="utf-8")
    return directory


def _oil(directory, **kwargs):
    window = get_sensor_window("WT-01", [SIGNAL], directory=directory, **kwargs)
    return window.features[0]


def test_a_steady_offset_is_flagged_with_its_known_score(tmp_path):
    found = _oil(_make(tmp_path, [56.0] * 20))
    assert (found.mean, found.mean_z, found.share_far, found.unusual) == (56.0, 3.0, 0.0, True)


def test_readings_at_the_baseline_are_not_flagged(tmp_path):
    found = _oil(_make(tmp_path, [49.0, 51.0] * 10))
    assert (found.mean_z, found.unusual) == (0.0, False)


def test_frequent_spikes_are_flagged_even_when_the_mean_is_not(tmp_path):
    found = _oil(_make(tmp_path, [58.0, 42.0, 50.0, 50.0] * 5))
    assert (found.mean_z, found.share_far, found.unusual) == (0.0, 0.5, True)


@pytest.mark.parametrize(("oil", "status"), [([56.0] * 11, "0"), ([56.0] * 20, "4")])
def test_too_little_comparable_data_is_not_assessed(tmp_path, oil, status):
    found = _oil(_make(tmp_path, oil, status))
    assert found.unusual is None and found.mean_z is None


def test_blank_readings_are_left_out_not_filled(tmp_path):
    found = _oil(_make(tmp_path, ["", *[56.0] * 19]))
    assert (found.readings, found.compared, found.mean) == (19, 19, 56.0)


def test_long_windows_are_thinned_and_dates_are_respected(tmp_path):
    directory = _make(tmp_path, [50.0] * 500)
    window = get_sensor_window("WT-01", [SIGNAL], directory=directory)
    assert window.readings == 500 and len(window.series) <= MAX_SERIES
    second_day = get_sensor_window("WT-01", start="2023-01-02", directory=directory)
    assert second_day.start == "2023-01-02T00:00:00" and second_day.readings == 356


def test_bad_requests_say_what_is_wrong(tmp_path):
    directory = _make(tmp_path, [50.0] * 20)
    with pytest.raises(ValueError, match="unknown signals: oil"):
        get_sensor_window("WT-01", ["oil"], directory=directory)
    with pytest.raises(NoTelemetry, match="has data from 2023-01-01"):
        get_sensor_window("WT-01", start="2030-01-01", end="2030-01-02", directory=directory)
    with pytest.raises(NoTelemetry):
        get_sensor_window("WT-06", directory=directory)


def test_every_paired_asset_has_data_and_states_its_limits():
    for number in range(1, 6):
        window = get_sensor_window(f"WT-0{number}")
        assert window.readings > 0 and set(HEALTH) <= {f.signal for f in window.features}
        assert any("different turbine" in note for note in window.notes)
