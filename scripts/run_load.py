"""Run a load run under a forced failure, against the real API served on this machine.

    uv run python scripts/run_load.py questions --fault F7
    uv run python scripts/run_load.py jobs --fault F7
    uv run python scripts/run_load.py answers --fault F0 --paid --cap-usd 5

"answers" measures the share of questions answered in full on a normal day: nothing is forced to
fail, job requests are left out, and the day's normal-day check must have passed first.

F7 makes no call to the model service and costs nothing. Any other fault calls it for what the
fault leaves alone, so it needs --paid. The full run is 100 questions or 30 jobs, 6 a minute,
and is written to eval/experiments/, once. A smaller --total is a rehearsal, written to logs/.
Request state is kept in memory, not Postgres, and searches run in process, not over MCP.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from turbine_integrity_copilot import (  # noqa: E402
    auth,
    deploy_checks,
    faults,
    loadtest,
    normal_day,
    observability,
    scenarios,
)
from turbine_integrity_copilot.agents.graph import build_graph  # noqa: E402
from turbine_integrity_copilot.api.app import build_app  # noqa: E402
from turbine_integrity_copilot.llm.gemini import GeminiLLM, vertex_client  # noqa: E402
from turbine_integrity_copilot.retrieval import embeddings, tools  # noqa: E402

FULL_SIZE = {"questions": 100, "jobs": 30, "answers": loadtest.FULL_REQUESTS}


def items_for(kind: str) -> list[dict]:
    every = scenarios.load_scenarios()
    if kind == "jobs":
        return [s for s in every if s["expects_work_order"] and not s.get("inspection")]
    return loadtest.question_items(every, job_requests=kind != "answers")


def uncommitted() -> str:
    return subprocess.run(
        ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def serve(app) -> tuple[uvicorn.Server, str]:
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    port = server.servers[0].sockets[0].getsockname()[1]
    return server, f"http://127.0.0.1:{port}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=list(FULL_SIZE))
    parser.add_argument("--fault", required=True, choices=list(faults.FAULTS))
    parser.add_argument("--total", type=int)
    parser.add_argument("--paid", action="store_true", help="allow calls to the model service")
    parser.add_argument("--cap-usd", type=float, help="with --paid: stop calling at this spend")
    parser.add_argument("--tag", help="a name for a later run, so the first result is kept")
    args = parser.parse_args()
    total = args.total or FULL_SIZE[args.kind]
    full = total >= FULL_SIZE[args.kind]
    name = f"load-{args.fault}-{args.kind}" + (f"-{args.tag}" if args.tag else "")
    if (args.kind == "answers") != (args.fault == "F0"):
        parser.error("answers runs with --fault F0, and F0 is only for answers")
    if args.kind == "answers":
        # One record a day, and no tag: every full-size attempt stays on record.
        if args.tag:
            parser.error("the full-answer run takes no --tag")
        today = datetime.now(UTC).date().isoformat()
        name = f"full-answers-{today}"
        if full:
            try:
                normal_day.require_passed(today)
            except normal_day.NotPassed as exc:
                parser.error(str(exc))
            if uncommitted():
                parser.error("commit everything first, so the result names what was run")
    results = ROOT / ("eval/experiments" if full else "logs") / f"{name}.json"
    if full and results.exists():
        parser.error("that run has results already; it is not overwritten")
    if args.fault in faults.FREE:
        real = None
        os.environ["GOOGLE_CLOUD_PROJECT"] = ""  # nothing can build a real client
    elif args.paid and args.cap_usd:
        load_dotenv(ROOT / ".env")
        real = vertex_client(180.0)
    else:
        parser.error(
            f"{args.fault} calls the paid model service; agree a price, then use --paid --cap-usd"
        )

    log = ROOT / "logs" / f"{name}.jsonl"
    log.unlink(missing_ok=True)
    observability.configure(log, service="turbine-load")
    client = faults.FaultyClient(args.fault, real, cap_usd=args.cap_usd)
    # The committed passages are cached; queries are sent, so that they can fail.
    cache = faults.QueriesAlwaysAsked(embed=embeddings.vertex_embedder(client))
    tools._embeddings = lambda: cache
    tools._index.cache_clear()
    for collection in ("documents", "work_orders"):
        tools._index(collection, "hybrid")  # loaded once, before requests arrive

    issuer = auth.LocalIssuer()
    verifier = issuer.verifier(auth.WORKFLOW_AUDIENCE)
    graph = build_graph(
        GeminiLLM(client=client),
        checkpointer=InMemorySaver(),
        authorise=auth.authoriser(verifier),
        separate_duties=True,
    )
    server, url = serve(build_app(graph=graph, verifier=verifier))
    started = datetime.now(UTC).isoformat(timespec="seconds")
    with httpx.Client(base_url=url, timeout=300) as http:
        runs = loadtest.run(
            deploy_checks.Client(http, issuer), args.kind, items_for(args.kind), total=total
        )
    server.should_exit = True
    client.release()

    events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    result = {
        "started": started,
        "code_version": commit,
        "fault_description": faults.FAULTS[args.fault],
        "full_size": full,
        **loadtest.report(args.kind, args.fault, runs, events),
    }
    # Forced failures and the service's own errors are kept apart.
    result["forced_hangs"] = dict(client.forced)
    result["service"] = client.service_report()
    result["spend_usd"] = round(client.spent_usd, 4)
    result["spend_cap_usd"] = args.cap_usd
    result["spend_cap_reached"] = client.cap_reached
    result["passed"] = result["passed"] and not client.cap_reached
    results.parent.mkdir(parents=True, exist_ok=True)
    results.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in result.items() if k != "runs"}, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
