# turbine-integrity-copilot

A wind-turbine asset-integrity copilot: multi-agent orchestration with LangGraph, multimodal retrieval over documents/images/telemetry, A2A vision inspection, MCP tools and human-approved drafting.

**Status:** Day 1 repository skeleton. No application features are built yet; only model smoke-test tooling exists.

## Current layout

| Path | Purpose |
|---|---|
| `config/models.toml` | Provider/model targets for the day-one smoke tests |
| `src/turbine_integrity_copilot/` | Python package (`config`, provider adapters, smoke runner) |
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

The smoke runner records provider, model, endpoint location, reported model, SDK versions, code version, status, latency and redacted error details. It never writes API keys or the GCP project ID to evidence.

## Day 1 model checks

On 2026-12-28 all nine smoke targets passed.

| Provider (endpoint) | Model | Checked |
|---|---|---|
| Vertex (`eu`) | `gemini-3.8-flash` | text, image input |
| Vertex (`eu`) | `gemini-3.5-flash-lite` | text |
| Vertex (`eu`) | `gemini-4-argon` | text, image input |
| Vertex (`eu`) | `gemini-embedding-2` | text and image embedding, 768 dimensions |
| OpenAI | `gpt-5.4-mini` | text |
| DeepSeek | `deepseek-chat` (reports `deepseek-flash`) | text |

These checks show that each model is reachable and accepts the input. They say nothing about quality. Image input was tested with a generated solid-colour square.

Evidence: `evidence/day1-model-smoke-20261228T220852Z.json`.

Cross-provider fallback is off by default. Any use of OpenAI/DeepSeek is limited to synthetic or public data.

## Notes

- This is synthetic/public-data portfolio work; no customer data.
- Planning documents live outside this repository; do not copy private notes or credentials into it.
- Build plan: see the project plan maintained outside the repo.

## Licence

The code is MIT licensed (see `LICENSE`). Datasets keep their own licences: see `docs/data-licences.md`.
