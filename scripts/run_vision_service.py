"""Run the Vision Inspector A2A service.

Needs AUTH_ISSUER and AUTH_JWKS to check callers' tokens (audience turbine-vision), plus
GOOGLE_CLOUD_PROJECT and Application Default Credentials.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import uvicorn  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from turbine_integrity_copilot import auth, observability  # noqa: E402
from turbine_integrity_copilot.vision.model import GeminiVision  # noqa: E402
from turbine_integrity_copilot.vision.service import build_app  # noqa: E402


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8801)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    observability.configure(service="vision-inspector")
    verifier = auth.from_env(auth.VISION_AUDIENCE)
    if not verifier:
        raise SystemExit("AUTH_ISSUER and AUTH_JWKS are required")
    app = build_app(
        model=GeminiVision(),
        image_dir=Path(os.environ.get("VISION_IMAGE_DIR", ROOT / "data/raw/wtbd/images")),
        verifier=verifier,
        url=os.environ.get("VISION_PUBLIC_URL", f"http://{args.host}:{args.port}"),
    )
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
