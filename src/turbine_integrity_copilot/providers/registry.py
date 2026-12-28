from __future__ import annotations

import os
from collections.abc import Mapping

from turbine_integrity_copilot.config import ProviderSpec

from .base import ProviderAdapter
from .gemini import GeminiVertexProvider
from .openai_compat import OpenAICompatibleProvider


class MissingCredential(RuntimeError):
    """Raised when a provider's local credential environment is not configured."""


def build_provider(
    spec: ProviderSpec,
    env: Mapping[str, str] | None = None,
    timeout: float = 30.0,
) -> ProviderAdapter:
    env = os.environ if env is None else env

    if spec.type == "vertex_gemini":
        project_env = spec.project_env or "GOOGLE_CLOUD_PROJECT"
        project = (env.get(project_env) or "").strip()
        if not project:
            raise MissingCredential(f"{project_env} is not set")
        location_env = spec.location_env or "GOOGLE_CLOUD_LOCATION"
        location = (env.get(location_env) or "").strip() or spec.default_location
        return GeminiVertexProvider(project=project, location=location, timeout=timeout)

    if spec.type == "openai_compatible":
        key_env = spec.api_key_env or ""
        api_key = (env.get(key_env) or "").strip()
        if not api_key:
            raise MissingCredential(f"{key_env} is not set")
        if not spec.base_url:
            raise ValueError(f"provider {spec.name!r} has no base_url configured")
        return OpenAICompatibleProvider(
            api_key=api_key,
            base_url=spec.base_url,
            target_provider=spec.name,
            timeout=timeout,
        )

    raise ValueError(f"unsupported provider type: {spec.type!r}")
