from __future__ import annotations

import pytest

from turbine_integrity_copilot.vision.actions import ACTIONS, PERSON_MUST_INSPECT, suggested_action
from turbine_integrity_copilot.vision.schemas import DEFECTS


def test_every_label_has_an_action():
    assert set(ACTIONS) == set(DEFECTS)


def test_the_most_severe_finding_wins():
    assert suggested_action("completed", ["corrosion", "hide_craze", "crack"]) == "urgent review"
    assert suggested_action("completed", ["corrosion", "hide_craze"]) == "closer inspection"


@pytest.mark.parametrize("status", ["unavailable", "image_unusable"])
def test_without_a_usable_inspection_a_person_inspects(status):
    assert suggested_action(status, ["corrosion"]) == PERSON_MUST_INSPECT


def test_no_findings_is_not_a_sound_blade():
    assert suggested_action("completed", []) == PERSON_MUST_INSPECT


def test_an_unknown_label_is_treated_as_severe():
    assert suggested_action("completed", ["corrosion", "delamination"]) == "urgent review"
