"""A pending approval survives a process restart, with state in Postgres (AG-02).

Runs only when TEST_DATABASE_URL points at a throwaway database.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

# The first process asks and stops at the confirmation, then ends.
FIRST = """
import sys
from api_helpers import ASKER, JOB, PLANNER, app_for, call, script
from test_api_postgres import database
from test_graph import TASK

with database() as saver:
    app = app_for(script(True), saver)
    status, body = call(app, "POST", "/requests", ASKER, json=JOB)
    path = "/requests/" + body["request_id"]
    status, body = call(app, "POST", path + "/confirm", PLANNER, json={"task_type": TASK})
    assert status == 200 and body["waiting_for"]["action"] == "approve", body
    print(path, PLANNER)
"""


def database():
    from contextlib import contextmanager

    from langgraph.checkpoint.postgres import PostgresSaver

    @contextmanager
    def opened():
        with PostgresSaver.from_conn_string(URL) as saver:
            saver.setup()
            yield saver

    return opened()


def test_approval_completes_in_a_new_process_and_no_token_is_stored():
    import psycopg
    from api_helpers import APPROVER, app_for, call, script

    root = Path(__file__).resolve().parents[1]
    paths = os.pathsep.join([str(root / "tests"), str(root / "src")])
    first = subprocess.run(  # noqa: S603 - our own script
        [sys.executable, "-c", FIRST],
        capture_output=True,
        text=True,
        env=os.environ | {"PYTHONPATH": paths},
        check=True,
        timeout=60,
    )
    path, planner = first.stdout.split()[-2:]

    with database() as saver:
        app = app_for(script(True), saver)
        status, body = call(app, "POST", path + "/approve", APPROVER, json={"approved": True})
    assert status == 200 and body["status"] == "approved"
    assert body["task_confirmation"]["confirmed_by"] == "planner"

    with psycopg.connect(URL) as connection:
        stored = b""
        for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            for row in connection.execute(f"SELECT * FROM {table}"):  # noqa: S608 - fixed names
                stored += repr(row).encode()
    assert stored and planner.split(".")[2].encode() not in stored
    assert APPROVER.split(".")[2].encode() not in stored
