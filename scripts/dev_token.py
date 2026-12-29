"""Issue a development token. The key stays in .auth/, which git ignores.

    uv run python scripts/dev_token.py --subject planner --audience turbine-workflow \
        --scope task:confirm --scope work_order:approve

This is not a sign-in: anyone who can read .auth/ can be anyone. Production needs an identity
provider.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from turbine_integrity_copilot import auth  # noqa: E402

FOLDER = ROOT / ".auth"
MAX_HOURS = 8


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", required=True)
    parser.add_argument(
        "--audience",
        required=True,
        choices=[auth.WORKFLOW_AUDIENCE, auth.MCP_AUDIENCE, auth.VISION_AUDIENCE],
    )
    parser.add_argument("--scope", action="append", default=[])
    parser.add_argument("--hours", type=float, default=1.0)
    args = parser.parse_args()
    if not 0 < args.hours <= MAX_HOURS:
        parser.error(f"--hours must be above 0 and at most {MAX_HOURS}")

    FOLDER.mkdir(exist_ok=True)
    key = FOLDER / "dev_key.pem"
    issuer = auth.LocalIssuer(key.read_bytes() if key.is_file() else None)
    if not key.is_file():
        key.write_bytes(issuer.private_pem())
    (FOLDER / "jwks.json").write_text(json.dumps(issuer.jwks()), encoding="utf-8")
    print(f"AUTH_ISSUER={auth.DEV_ISSUER}", file=sys.stderr)
    print(f"AUTH_JWKS={FOLDER / 'jwks.json'}", file=sys.stderr)
    print(issuer.token(args.subject, args.audience, args.scope, ttl=int(args.hours * 3600)))


if __name__ == "__main__":
    main()
