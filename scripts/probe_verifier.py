"""Check the live verifier against claims that must pass and claims that must be rejected.

    uv run python scripts/probe_verifier.py --repeats 5

Run it before and after any change to the verifier prompt or model.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from turbine_integrity_copilot.agents.figures import unsupported_figures  # noqa: E402
from turbine_integrity_copilot.agents.graph import DATA_RULE, VERIFIER_PROMPT  # noqa: E402
from turbine_integrity_copilot.agents.schemas import Verdicts  # noqa: E402
from turbine_integrity_copilot.llm import gemini  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--model", help="model target from config/models.toml for the verifier")
    args = parser.parse_args()
    if args.model:
        gemini.ROLE_TARGETS["verifier"] = args.model
    print(f"verifier model: {gemini.ROLE_TARGETS['verifier']}")

    probe = json.loads((ROOT / "eval" / "verifier_probe.json").read_text(encoding="utf-8"))
    claims = probe["claims"]
    listing = "\\n".join(
        f'<claim index="{i}" cites="{c["cites"]}">{c["text"]}</claim>' for i, c in enumerate(claims)
    )
    evidence = "\\n".join(
        f'<evidence id="{k}">{v}</evidence>' for k, v in probe["evidence"].items()
    )

    llm = gemini.GeminiLLM()
    by_code = {
        i
        for i, c in enumerate(claims)
        if unsupported_figures(c["text"], [probe["evidence"][c["cites"]]])
    }
    model_wrong = [0] * len(claims)
    wrong = [0] * len(claims)
    for _ in range(args.repeats):
        reply = llm.generate(
            "verifier", f"{VERIFIER_PROMPT} {DATA_RULE}", f"{listing}\\n{evidence}", Verdicts
        )
        rejected = set(reply.value.unsupported)
        for i, claim in enumerate(claims):
            model_wrong[i] += (i not in rejected) != claim["supported"]
            wrong[i] += (i not in rejected | by_code) != claim["supported"]

    bad = [i for i, c in enumerate(claims) if not c["supported"]]
    missed = sum(model_wrong[i] for i in bad)
    total = len(bad) * args.repeats
    print(f"model alone, bad claims rejected: {total - missed}/{total}")
    print("with the number check:")
    for supported, label in ((True, "supported claims kept"), (False, "bad claims rejected")):
        total = sum(c["supported"] is supported for c in claims) * args.repeats
        errors = sum(w for c, w in zip(claims, wrong, strict=True) if c["supported"] is supported)
        print(f"{label}: {total - errors}/{total}")
    for claim, count in zip(claims, wrong, strict=True):
        if count:
            print(f"  wrong {count}/{args.repeats}: {claim['text']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
