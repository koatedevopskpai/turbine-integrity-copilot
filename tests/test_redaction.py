"""Personal data is removed from typed text before storage and model calls (SEC-03)."""

from __future__ import annotations

import json

import pytest
from api_helpers import ASKER, app_for, call, script
from langgraph.checkpoint.memory import InMemorySaver
from test_mcp import _run

from turbine_integrity_copilot import redaction, scenarios
from turbine_integrity_copilot.config import REPO_ROOT
from turbine_integrity_copilot.mcp_tools.server import build_server

PERSONAL = {
    "jo.bloggs+work@example.co.uk": "email",
    "07700 900123": "phone",
    "01865 496000": "phone",
    "(01865) 496000": "phone",
    "+44 20 7946 0958": "phone",
    "+44 (0)1865 496000": "phone",
    "+1 415 555 0132": "phone",
    "QQ 12 34 56 C": None,  # QQ is never issued, so it is not a National Insurance number
    "AB 12 34 56 C": "NI number",
    "ab123456c": "NI number",
    "OX11 0QX": "postcode",
    "SW1A1AA": "postcode",
}


@pytest.mark.parametrize(("value", "kind"), PERSONAL.items())
def test_each_kind_is_replaced(value, kind):
    text, found = redaction.redact(f"Call about WT-01: {value} today")
    if kind is None:
        assert not found and value in text
    else:
        assert found == {kind: 1} and text == f"Call about WT-01: [{kind}] today"


@pytest.mark.parametrize(
    "text",
    [
        "WT-01 work order WO-003 from 2024-03-12 and incident INC-002",
        "Torque M36 bolts to 2,800 Nm, and M8 2nd stage fasteners",
        "BS EN 361:2002 harness, BS 7671, ISO 45001 and IEC 61400-25",
        "Oxygen 19.5 to 23.5 per cent, wind below 12 m/s, 690 V, 1500 rpm",
        "Part 4471-0093, serial SN00012345, reading 0.0000125 at 10:30",
        "Lightning at 0300 hours; 05/06/2025; 100000 cycles",
    ],
)
def test_engineering_text_is_left_alone(text):
    assert redaction.redact(text) == (text, {})


def test_no_evaluation_question_or_work_record_changes():
    """Redaction must not alter what the recorded results were measured on."""
    files = list((REPO_ROOT / "eval").glob("*.jsonl"))
    files.append(REPO_ROOT / "data" / "corpus" / "work_orders.jsonl")
    for path in files:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if not line:
                continue
            item = json.loads(line)
            for key in ("question", "query", "text"):
                if isinstance(item.get(key), str):
                    assert not redaction.redact(item[key])[1], (path.name, item[key])
    assert scenarios.load_scenarios()


SECRET = "jo.bloggs@example.com"


def _everything_saved(saver) -> str:
    return (
        repr(list(saver.list(None))) + repr(saver.storage) + repr(saver.writes) + repr(saver.blobs)
    )


def test_a_request_over_http_never_stores_or_sends_the_identifier():
    llm, saver = script(False), InMemorySaver()
    body = {"question": f"Check the converter cabinet, ask {SECRET}", "asset_id": "WT-01"}
    status, reply = call(app_for(llm, saver), "POST", "/requests", ASKER, json=body)
    assert status == 201 and reply["redactions"] == {"email": 1}
    assert SECRET not in repr(llm.__dict__) and SECRET not in _everything_saved(saver)
    assert "[email]" in _everything_saved(saver)


def test_a_tool_call_searches_without_the_identifier():
    asked: list[str] = []

    def search(query, **kwargs):
        asked.append(query)
        return []

    server = build_server(search_documents=search, search_work_orders=search)
    for name in ("search_documents", "search_work_orders"):
        _run(server, name, {"query": f"converter fault reported by {SECRET}"})
    assert asked == ["converter fault reported by [email]"] * 2
