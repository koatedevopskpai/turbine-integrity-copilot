"""Run the deployment plan's pass checks against a workflow API.

    uv run python scripts/check_deployment.py access --url https://...
    uv run python scripts/check_deployment.py image --url https://...
    uv run python scripts/check_deployment.py pause --url https://...    # then restart
    uv run python scripts/check_deployment.py resume --url https://...
    uv run python scripts/check_deployment.py scenarios --url https://...
    uv run python scripts/check_deployment.py load --url https://...     # 100 questions
    uv run python scripts/check_deployment.py jobs --url https://...     # 30 jobs

Signs with the development key in .auth/. All but access and resume call Vertex and cost money.
Results go to evidence/deployment/checks-<date>.json, without model text or the address. A load
result is not overwritten. "load" and "jobs" use the pass marks of docs/success-criteria.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import httpx  # noqa: E402

from turbine_integrity_copilot import (  # noqa: E402
    auth,
    deploy_checks,
    loadtest,
    normal_day,
    scenarios,
)

EVIDENCE = ROOT / "evidence" / "deployment"
LOADS = {"load": ("questions", 100), "jobs": ("jobs", 30)}
PENDING = ROOT / "logs" / "pending-approval.txt"
BASELINE = ROOT / "eval" / "experiments" / "after-injection-fixes.json"


def safe_url(url: str) -> str:
    """Tokens are sent, so plain HTTP is allowed only to this machine."""
    parts = urlsplit(url)
    if parts.scheme == "https" or (parts.scheme == "http" and parts.hostname == "127.0.0.1"):
        return url.rstrip("/")
    raise SystemExit("use https, or http://127.0.0.1")


def passing_on_the_command_line() -> set[str]:
    runs = json.loads(BASELINE.read_text(encoding="utf-8"))["runs"]
    failed = {r["id"] for r in runs if not all(r["checks"].values())}
    return {r["id"] for r in runs} - failed


def results_path(day: str) -> Path:
    return EVIDENCE / f"checks-{day}.json"


def normal_day_passed(day: str) -> bool:
    try:
        normal_day.require_passed(day)
    except normal_day.NotPassed:
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "check", choices=["access", "image", "pause", "resume", "scenarios", *LOADS]
    )
    parser.add_argument("--url", required=True)
    parser.add_argument("--requests", type=int, help="fewer than the full size cannot pass")
    args = parser.parse_args()
    today = datetime.now(UTC).date().isoformat()
    path = results_path(today)
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if args.check in LOADS and args.check in saved:
        parser.error(f"{path.name} already holds a {args.check} result; it is not overwritten")
    key = ROOT / ".auth" / "dev_key.pem"
    issuer = auth.LocalIssuer(key.read_bytes())

    with httpx.Client(base_url=safe_url(args.url), timeout=300) as http:
        client = deploy_checks.Client(http, issuer)
        if args.check == "access":
            rows = deploy_checks.access(client)
            result = {"passed": all(r["passed"] for r in rows), "rows": rows}
        elif args.check == "image":
            rows = deploy_checks.image(client)
            result = {"passed": all(r["passed"] for r in rows), "rows": rows}
        elif args.check == "pause":
            rows, request_id = deploy_checks.pause(client)
            PENDING.parent.mkdir(exist_ok=True)
            PENDING.write_text(request_id or "", encoding="utf-8")
            result = {"passed": all(r["passed"] for r in rows), "rows": rows}
        elif args.check == "resume":
            rows = deploy_checks.resume(client, PENDING.read_text(encoding="utf-8").strip())
            result = {"passed": all(r["passed"] for r in rows), "rows": rows}
        elif args.check == "scenarios":
            result = deploy_checks.run_scenarios(
                client, scenarios.load_scenarios(), passing_on_the_command_line()
            )
        else:
            kind, full_size = LOADS[args.check]
            every = scenarios.load_scenarios()
            if kind == "jobs":
                items = [s for s in every if s["expects_work_order"] and not s.get("inspection")]
            else:
                # Job requests are left out, as in the full-answer run (ADR-048).
                items = loadtest.question_items(every, job_requests=False)
            result = loadtest.deployed(client, kind, items, total=args.requests or full_size)
            # The 90% mark applies only on a day that passed the check; it is reported apart.
            if kind == "questions":
                result["normal_day_check_passed"] = normal_day_passed(today)
                result["full_target_met"] = result["full_share"] >= loadtest.FULL_SHARE

    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    saved[args.check] = result | {"at": datetime.now(UTC).isoformat(timespec="seconds")}
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
