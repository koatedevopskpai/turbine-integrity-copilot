from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

from turbine_integrity_copilot.config import REPO_ROOT, ModelConfig, TargetSpec, resolve_model
from turbine_integrity_copilot.providers.base import ProviderAdapter, SmokeResult, skipped
from turbine_integrity_copilot.providers.registry import MissingCredential, build_provider

ProviderFactory = Callable[[Any, Mapping[str, str], float], ProviderAdapter]
EVIDENCE_DIR = REPO_ROOT / "evidence"
MAX_DETAIL = 500
SDK_PACKAGES = ("google-genai", "openai")


def _secret_values(env: Mapping[str, str]) -> list[str]:
    names = (
        "GOOGLE_CLOUD_PROJECT",
        "OPENAI_API_KEY",
        "DEEPSEEK_API_KEY",
        "ANTHROPIC_API_KEY",
    )
    return [str(env[name]) for name in names if env.get(name) and len(str(env[name])) >= 4]


def redact_text(text: str | None, env: Mapping[str, str]) -> str | None:
    if text is None:
        return None
    redacted = text
    for secret in sorted(_secret_values(env), key=len, reverse=True):
        redacted = redacted.replace(secret, "<redacted>")
    return redacted


def redact_result(result: SmokeResult, env: Mapping[str, str]) -> SmokeResult:
    # Redact before truncating, so a secret cut at the limit cannot leak in part.
    detail = redact_text(result.detail, env)
    return replace(result, detail=detail[:MAX_DETAIL] if detail else detail)


def run_smoke(
    config: ModelConfig,
    *,
    target_ids: list[str] | None = None,
    include_optional: bool = True,
    env: Mapping[str, str] | None = None,
    timeout: float = 30.0,
    provider_factory: ProviderFactory = build_provider,
) -> dict:
    """Run provider smoke tests and return a redacted evidence record."""
    env = os.environ if env is None else env
    selected = set(target_ids) if target_ids else None
    results: list[SmokeResult] = []

    for target in config.targets:
        if selected is not None and target.id not in selected:
            continue
        if not include_optional and target.optional:
            continue
        results.append(_run_target(config, target, env, timeout, provider_factory))

    summary = {
        "total": len(results),
        "ok": sum(1 for item in results if item.status == "ok"),
        "skipped": sum(1 for item in results if item.status == "skipped"),
        "error": sum(1 for item in results if item.status == "error"),
    }
    return {
        "step": "day1-model-smoke",
        "utc": datetime.now(UTC).isoformat(),
        "code_version": code_version(),
        "sdk_versions": {name: version(name) for name in SDK_PACKAGES},
        "targets": [item.to_dict() for item in results],
        "summary": summary,
    }


def code_version() -> str:
    """Short commit hash, marked -dirty when tracked files have uncommitted changes."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()

    try:
        commit = git("rev-parse", "--short", "HEAD")
        dirty = git("status", "--porcelain", "--untracked-files=no")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return f"{commit}-dirty" if dirty else commit


def _run_target(
    config: ModelConfig,
    target: TargetSpec,
    env: Mapping[str, str],
    timeout: float,
    provider_factory: ProviderFactory,
) -> SmokeResult:
    model = resolve_model(target, env)
    if not model:
        env_name = target.model_env or "model"
        return skipped(target, "", f"{env_name} is not set")
    spec = config.providers[target.provider]
    try:
        provider = provider_factory(spec, env, timeout)
    except MissingCredential as exc:
        return skipped(target, model, str(exc))
    except Exception as exc:  # noqa: BLE001 - record config/init failure without leaking secrets
        return redact_result(
            SmokeResult(
                target_id=target.id,
                provider=target.provider,
                model=model,
                kind=target.kind,
                role=target.role,
                status="error",
                error_type=type(exc).__name__,
                detail=str(exc),
            ),
            env,
        )
    return redact_result(provider.smoke(target, model, timeout), env)


def write_evidence(record: dict, output: Path | None = None) -> Path:
    path = output
    if path is None:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        path = EVIDENCE_DIR / f"day1-model-smoke-{stamp}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return path


def describe_targets(config: ModelConfig, env: Mapping[str, str] | None = None) -> list[dict]:
    """Return a credential-free summary for --check-config."""
    env = os.environ if env is None else env
    rows = []
    for target in config.targets:
        spec = config.providers[target.provider]
        if spec.type == "vertex_gemini":
            project_env = spec.project_env or "GOOGLE_CLOUD_PROJECT"
            configured = bool((env.get(project_env) or "").strip())
            credential_hint = f"{project_env} {'set' if configured else 'missing'}; ADC required"
        elif spec.type == "openai_compatible":
            key_env = spec.api_key_env or ""
            configured = bool((env.get(key_env) or "").strip())
            credential_hint = f"{key_env} {'set' if configured else 'missing'}"
        else:
            credential_hint = "unknown provider type"
        rows.append(
            {
                "id": target.id,
                "provider": target.provider,
                "model": resolve_model(target, env) or "<model env missing>",
                "kind": target.kind,
                "optional": target.optional,
                "credential": credential_hint,
            }
        )
    return rows
