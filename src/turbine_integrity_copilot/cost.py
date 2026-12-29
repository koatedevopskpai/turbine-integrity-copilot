"""Estimated model cost from token counts and the dated prices in config/prices.toml.

An estimate, not a bill: it ignores discounts, cached input and long-context rates.
"""

from __future__ import annotations

import tomllib
from datetime import UTC, date, datetime
from functools import cache

from turbine_integrity_copilot.config import REPO_ROOT


@cache
def _prices() -> list[dict]:
    with (REPO_ROOT / "config" / "prices.toml").open("rb") as handle:
        return tomllib.load(handle)["price"]


def cost_usd(
    model: str, input_tokens: int, output_tokens: int, on: date | None = None
) -> float | None:
    """None when there is no price for the model on that day, so it is never counted as free."""
    day = on or datetime.now(UTC).date()
    for price in _prices():
        name = price["model"]
        # The API may report a dated version, such as "<name>-001".
        if (model == name or model.startswith(f"{name}-0")) and (
            price.get("from", date.min) <= day <= price.get("until", date.max)
        ):
            return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
    return None
