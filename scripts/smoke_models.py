"""Day-one provider/model smoke test.

Usage:
    uv run python scripts/smoke_models.py --check-config
    uv run python scripts/smoke_models.py
    uv run python scripts/smoke_models.py --skip-optional --output evidence/day1.json

Live results are written to evidence/ as redacted JSON (no API keys, no project ID).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from turbine_integrity_copilot.config import load_model_config  # noqa: E402
from turbine_integrity_copilot.smoke import describe_targets, run_smoke, write_evidence  # noqa: E402


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="print targets and credential presence; no network calls",
    )
    parser.add_argument(
        "--target", action="append", dest="targets", help="limit to one or more target IDs"
    )
    parser.add_argument(
        "--skip-optional",
        action="store_true",
        help="do not call optional providers (OpenAI/DeepSeek)",
    )
    parser.add_argument("--output", type=Path, default=None, help="evidence output path")
    parser.add_argument("--timeout", type=float, default=30.0, help="per-call timeout in seconds")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    config = load_model_config()

    if args.check_config:
        rows = describe_targets(config)
        print(json.dumps(rows, indent=2))
        return 0

    if args.targets:
        unknown = sorted(set(args.targets) - {target.id for target in config.targets})
        if unknown:
            print(f"unknown target(s): {', '.join(unknown)}", file=sys.stderr)
            return 2

    record = run_smoke(
        config,
        target_ids=args.targets,
        include_optional=not args.skip_optional,
        timeout=args.timeout,
    )
    output = write_evidence(record, args.output)
    print(json.dumps({"summary": record["summary"], "evidence": str(output)}, indent=2))
    for item in record["targets"]:
        if item["status"] != "ok":
            detail = item.get("detail", "")
            print(f"{item['status'].upper():7} {item['target_id']}: {detail}")
    return 1 if record["summary"]["error"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
