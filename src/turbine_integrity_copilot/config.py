from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODELS_CONFIG = REPO_ROOT / "config" / "models.toml"


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    type: str
    base_url: str | None = None
    api_key_env: str | None = None
    project_env: str | None = None
    location_env: str | None = None
    default_location: str = "eu"


@dataclass(frozen=True)
class TargetSpec:
    id: str
    provider: str
    role: str
    kind: str
    model: str | None = None
    model_env: str | None = None
    default_model: str | None = None
    dimensions: int | None = None
    optional: bool = False


@dataclass(frozen=True)
class ModelConfig:
    providers: dict[str, ProviderSpec]
    targets: tuple[TargetSpec, ...]

    def target(self, target_id: str) -> TargetSpec:
        for target in self.targets:
            if target.id == target_id:
                return target
        raise KeyError(f"unknown target: {target_id}")


def load_model_config(path: Path = DEFAULT_MODELS_CONFIG, *, load_env: bool = True) -> ModelConfig:
    """Load provider/target definitions from TOML and optionally local .env."""
    if load_env:
        load_dotenv(REPO_ROOT / ".env", override=False)

    data = tomllib.loads(path.read_text(encoding="utf-8"))

    providers: dict[str, ProviderSpec] = {}
    for name, raw in data.get("providers", {}).items():
        providers[name] = ProviderSpec(
            name=name,
            type=raw["type"],
            base_url=raw.get("base_url"),
            api_key_env=raw.get("api_key_env"),
            project_env=raw.get("project_env"),
            location_env=raw.get("location_env"),
            default_location=raw.get("default_location", "eu"),
        )

    targets = tuple(
        TargetSpec(
            id=raw["id"],
            provider=raw["provider"],
            role=raw.get("role", ""),
            kind=raw.get("kind", "text"),
            model=raw.get("model"),
            model_env=raw.get("model_env"),
            default_model=raw.get("default_model"),
            dimensions=raw.get("dimensions"),
            optional=bool(raw.get("optional", False)),
        )
        for raw in data.get("targets", [])
    )

    for target in targets:
        if target.provider not in providers:
            raise ValueError(
                f"target {target.id!r} references unknown provider {target.provider!r}"
            )

    return ModelConfig(providers=providers, targets=targets)


def resolve_model(target: TargetSpec, env: dict[str, str] | None = None) -> str:
    """Resolve a target's model ID from explicit config, env override, or default."""
    env = os.environ if env is None else env
    if target.model:
        return target.model
    if target.model_env:
        value = env.get(target.model_env, "").strip()
        if value:
            return value
    return (target.default_model or "").strip()
