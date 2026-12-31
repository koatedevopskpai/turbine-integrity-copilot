"""Run the normal-day gate once. It calls the paid model service, so it needs --paid.

    uv run python scripts/check_normal_day.py --paid

20 calls, one at a time, no retries. One attempt a day (UTC); once started the result stands,
even if it is interrupted. Written to eval/normal_day/<date>.json.
--write-prompts rebuilds the fixed prompts and calls nothing.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dotenv import load_dotenv  # noqa: E402

from turbine_integrity_copilot import normal_day, observability  # noqa: E402
from turbine_integrity_copilot.llm.gemini import GeminiLLM  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paid", action="store_true", help="allow the 20 model calls")
    parser.add_argument("--write-prompts", action="store_true")
    args = parser.parse_args()
    if args.write_prompts:
        text = json.dumps(normal_day.build_prompts(), indent=2, ensure_ascii=False)
        normal_day.PROMPTS_PATH.write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {normal_day.PROMPTS_PATH.name}")
        return 0
    if not args.paid:
        parser.error("this calls the paid model service; agree a time and price, then use --paid")
    load_dotenv(ROOT / ".env")
    today = datetime.now(UTC).date().isoformat()
    observability.configure(ROOT / "logs" / f"normal-day-{today}.jsonl")
    prompts = json.loads(normal_day.PROMPTS_PATH.read_text(encoding="utf-8"))
    llm = GeminiLLM(timeout=normal_day.CALL_LIMIT_SECONDS, attempts=1)
    path = normal_day.RESULTS_DIR / f"{today}.json"
    try:
        record = normal_day.run(llm, prompts, path)
    except normal_day.AlreadyRun as exc:
        parser.error(str(exc))
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    record["code_version"] = commit
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in record.items() if k != "calls"}, indent=2))
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
