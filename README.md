# field-ops-copilot

A wind-turbine asset-integrity copilot: multi-agent orchestration with LangGraph, multimodal retrieval over documents/images/telemetry, A2A vision inspection, MCP tools and human-approved drafting.

**Status:** Day 1 repository skeleton. No application features are built yet; only the provider interface and model smoke-test tooling exist.

## Current layout

| Path | Purpose |
|---|---|
| `config/models.toml` | Provider/model targets for the day-one smoke tests |
| `src/field_ops_copilot/` | Python package (`config`, provider adapters, smoke runner) |
| `scripts/smoke_models.py` | Live provider smoke test; writes redacted JSON evidence |
| `docs/` | Draft planning documents and data/licence notes |
| `tests/` | Offline unit tests using fake providers |
| `data/` | Raw downloads are ignored; add download scripts here |
| `evidence/` | Redacted live evidence files |

## Quickstart

Requires Python 3.13+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev
uv run pytest
uv run ruff check .
```

Copy `.env.example` to `.env` and fill in values for the providers you want to test. `.env` is ignored by git.

```bash
# Live smoke test (calls enabled providers; writes redacted evidence)
uv run python scripts/smoke_models.py

# Offline check only (no network / provider credentials needed)
uv run python scripts/smoke_models.py --check-config
```

The smoke runner records provider, model, endpoint location, status, latency and redacted error details. It never writes API keys or the GCP project ID to evidence.

## Day 1 model targets

- Vertex Gemini: `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-4-argon`, `gemini-embedding-2` (768 dimensions)
- OpenAI: text model chosen with `OPENAI_MODEL` (requires `OPENAI_API_KEY`)
- DeepSeek: optional text-only judge (`deepseek-chat` by default; requires `DEEPSEEK_API_KEY`)

Cross-provider fallback is off by default. Any use of OpenAI/DeepSeek is limited to synthetic or public data.

## Day 1 smoke evidence

Full smoke test on 2026-12-28 passed all six targets:

- Vertex `eu`: `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-4-argon`, `gemini-embedding-2` (768 dimensions)
- OpenAI: `gpt-5.4-mini` (text)
- DeepSeek: `deepseek-chat` (optional text-only judge)

Evidence: `evidence/day1-model-smoke-20261228T220315Z.json` (earlier Vertex-only run: `evidence/day1-vertex-smoke-20261228T215303Z.json`).

## Notes

- This is synthetic/public-data portfolio work; no customer data.
- Planning documents live outside this repository; do not copy private notes or credentials into it.
- Build plan: see the project plan maintained outside the repo.
