from __future__ import annotations

import re

from turbine_integrity_copilot.config import REPO_ROOT

ROW = re.compile(r"^\| ([A-Z0-9]+-\d{2}) \|[^|]*\|([^|]*)\|([^|]*)\|$", re.M)


def test_requirement_ids_are_unique_and_built_ones_name_real_tests():
    """Known limitation: checks that the named files exist, not that they test the requirement."""
    rows = ROW.findall((REPO_ROOT / "docs" / "prd.md").read_text(encoding="utf-8"))
    ids = [row[0] for row in rows]
    assert len(ids) >= 20 and len(ids) == len(set(ids))
    for identifier, status, verified_by in rows:
        # A status may add a note, but must start with one of these so no row escapes the check.
        status = status.strip()
        assert status.startswith(("Built", "Planned")), identifier
        if status.startswith("Built"):
            tests = re.findall(r"tests/\w+\.py", verified_by)
            assert tests and all((REPO_ROOT / t).exists() for t in tests), identifier
