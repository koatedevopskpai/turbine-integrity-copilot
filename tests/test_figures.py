from __future__ import annotations

import pytest

from turbine_integrity_copilot.agents.figures import unsupported_figures

SOURCE = "One of four yaw motors failed above 1,000 V ac after 2.50 hours. See BS 7671."


@pytest.mark.parametrize(
    "claim",
    [
        "One of 4 yaw motors failed.",
        "The limit is 1000 V.",
        "It ran for 2.5 hours under BS 7671.",
        "On WT-01, WO-003 and hse-hsg85#043 report a fault.",
        "Inspect the motor.",
    ],
)
def test_numbers_in_the_source_or_in_identifiers_pass(claim):
    assert not unsupported_figures(claim, [SOURCE])


def test_an_invented_number_is_reported():
    assert unsupported_figures("Reset the brake torque to 450 Nm.", [SOURCE]) == {"450"}
    assert unsupported_figures("Replace all five motors.", [SOURCE]) == {"5"}
