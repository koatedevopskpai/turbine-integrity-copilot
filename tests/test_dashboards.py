"""Every metric a panel or alert asks for is one the code records."""

from __future__ import annotations

import json
import re

from turbine_integrity_copilot import observability
from turbine_integrity_copilot.config import REPO_ROOT

FOLDER = REPO_ROOT / "observability"


def _recorded() -> set[str]:
    source = (REPO_ROOT / "src/turbine_integrity_copilot/observability.py").read_text("utf-8")
    names = re.findall(r'create_(?:counter|histogram)\(\s*"([^"]+)"', source)
    return {n.replace(".", "_") for n in names}


def test_panels_and_alerts_use_recorded_metrics():
    text = (FOLDER / "dashboard.json").read_text("utf-8") + (FOLDER / "alerts.yaml").read_text(
        "utf-8"
    )
    asked = set(re.findall(r"tic_[a-z_]+", text))
    for name in asked:
        stem = re.sub(r"(_seconds)?(_bucket|_count|_sum|_total)$", "", name)
        assert stem in _recorded(), name
    assert {"tic_llm_attempts_total", "tic_limited_total", "tic_llm_breaker_total"} <= asked


def test_a_limited_result_is_counted_by_step_and_cause(monkeypatch):
    seen = []
    monkeypatch.setattr(observability._limited, "add", lambda n, labels: seen.append(labels))
    observability.event("limited_result", reason="drafter: timeout")
    assert seen == [{"step": "drafter", "cause": "timeout"}]


def test_every_alert_has_a_threshold_and_points_to_the_runbook():
    groups = json.loads((FOLDER / "alerts.yaml").read_text("utf-8"))["groups"]
    rules = groups[0]["rules"]
    assert len(rules) == 6 and len({r["uid"] for r in rules}) == 6
    assert all("docs/runbook.md" in r["annotations"]["summary"] for r in rules)
    assert (REPO_ROOT / "docs" / "runbook.md").is_file()
