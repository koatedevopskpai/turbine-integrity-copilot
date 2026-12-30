# turbine-integrity-copilot

A wind-turbine asset-integrity copilot: multi-agent orchestration with LangGraph, multimodal retrieval over documents/images/telemetry, A2A vision inspection, MCP tools and human-approved drafting.

**Status:** a working prototype on public and mock data, not a production system. Built and tested: hybrid search with citations, a LangGraph workflow with token-checked approval, a Vision Inspector over A2A (accuracy too low for decisions), read-only MCP tools including sensor readings, and tracing. Two services have been deployed to Cloud Run briefly and destroyed. Not built: a web API, a deployed workflow and an identity provider; the workflow does not yet use sensor data. Requirement status: `docs/prd.md`.

## Current layout

| Path | Purpose |
|---|---|
| `config/models.toml` | Provider/model targets for the day-one smoke tests |
| `src/turbine_integrity_copilot/` | Python package (`config`, provider adapters, smoke runner) |
| `scripts/smoke_models.py` | Live provider smoke test; writes redacted JSON evidence |
| `docs/` | Business case, requirements, success criteria, decisions, data licences |
| `tests/` | Offline unit tests |
| `corpus/`, `data/corpus/` | Pinned source list and the committed text corpus |
| `eval/` | Labelled queries and retrieval baselines |
| `evidence/` | Redacted live evidence files |

## Logs

Each request has one trace ID across the workflow, the vision service and the MCP tools. `ask.py` writes one JSON line per step and model call to `logs/events.jsonl` (ignored by git), without question text or names (ADR-021). ### Traces and dashboard

```
docker compose -f compose.observability.yaml up -d
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318 uv run python scripts/ask.py "..."
```

Grafana is at http://127.0.0.1:3000 (no login: this image allows anonymous access, so it is bound to this machine only). The "Turbine copilot" dashboard shows outcomes, latency, tokens and estimated cost; traces are under Explore, Tempo, by the `trace_id` that `ask.py` prints. There are no alerts and no cloud export (ADR-023).

Each model call is priced from `config/prices.toml` (ADR-022). On the development scenarios a request averaged about USD 0.007 with the drafter on low reasoning (ADR-028), against 0.015 before; prices double from 2027-01-01. This is an estimate that leaves out vision and embeddings.

## Tokens

Confirmation, approval, MCP over HTTP and the Vision Inspector accept only signed (RS256) tokens with the right issuer, audience, expiry and scope. For local use:

```
uv run python scripts/dev_token.py --subject planner --audience turbine-workflow --scope task:confirm --scope work_order:approve
```

It prints `AUTH_ISSUER` and `AUTH_JWKS` to set, then the token. **This is not a sign-in:** anyone who can read `.auth/` can be anyone. No identity provider is connected.

| Audience | Scopes |
|---|---|
| `turbine-workflow` | `task:confirm`, `work_order:approve` |
| `turbine-mcp` | `documents:read`, `records:read`, `safety:read`, `procedures:read`, `telemetry:read` |
| `turbine-vision` | `vision:inspect` |

## Tools over MCP

Five read-only tools: `search_documents`, `search_work_orders`, `check_safety_policy`, `get_approved_procedure` (ADR-020) and `get_sensor_window` (ADR-024).

`get_sensor_window` returns readings and rule-based flags from public data ([CARE to Compare](https://doi.org/10.5281/zenodo.15846963), CC BY-SA 4.0, see `data/telemetry/LICENCE.md`). **It is not fault detection:** on the two datasets that end in a fault, it did not flag the failing part. The workflow does not use it yet.

```
uv run python scripts/run_mcp_server.py                    # stdio, for a local client
uv run python scripts/ask.py "..." --mcp stdio             # the workflow's searches over MCP
```

For HTTP, set `AUTH_ISSUER` and `AUTH_JWKS` and run with `--transport http`; callers need a signed token for `turbine-mcp` with a scope per tool.

## Blade inspection over A2A

The supervisor delegates image inspection to a separate Vision Inspector service (A2A 1.0, ADR-017).

```
uv run python scripts/download_blades.py
# terminal 1, with AUTH_ISSUER and AUTH_JWKS set
uv run python scripts/run_vision_service.py
# terminal 2, VISION_AGENT_URL=http://127.0.0.1:8801 and VISION_AGENT_TOKEN from dev_token.py
uv run python scripts/ask.py "What damage is on this blade?" --image 0
```

One live handoff (2026-12-29):

```
supervisor     gemini-3.5-flash-lite   3.1 s
inspect_image  trace 362a7c8d...       service logged the same trace: 2 findings
retrieval      gemini-3.5-flash-lite   0.7 s
drafter        gemini-3.8-flash       49.6 s
verifier       gemini-3.8-flash        6.7 s
```

**The inspection model is not accurate enough to make decisions with.** On a held-out test run of 161 images it scored macro F1 0.61, against 0.93 for a second human annotator, and flagged 84 of 89 images with crack-type damage, with many extra flags. There are no healthy blades in the data. See `docs/success-criteria.md`.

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

## Retrieval

```bash
uv run python scripts/evaluate.py --retriever dense   # or bm25, hybrid
uv run python scripts/build_corpus.py                 # rebuild the corpus from the pinned sources
uv run python scripts/build_embeddings.py             # embed new text (needs Vertex access)
```

Document search on the dev queries.

Paraphrased questions (26):

| Retriever | Recall@5 | nDCG@10 |
|---|---|---|
| BM25 | 0.58 | 0.52 |
| Dense (`gemini-embedding-2`) | 0.92 | 0.80 |
| Hybrid (rank fusion) | 0.88 | 0.66 |

Identifiers such as standard numbers (18):

| Retriever | Recall@5 | nDCG@10 |
|---|---|---|
| BM25 | 1.00 | 0.93 |
| Dense (`gemini-embedding-2`) | 0.50 | 0.46 |
| Hybrid (rank fusion) | 1.00 | 0.89 |

Hybrid is the only one that handles both. Labels were drafted by an AI model; the paraphrased questions were reviewed by the project owner, the identifier queries were not, and the held-out set has not been run. See `docs/success-criteria.md` for the limits of these numbers.

Embeddings are cached in `data/embeddings/`, so evaluation and CI need no cloud credentials.

## Workflow

```mermaid
flowchart LR
    S[Supervisor] --> R[Retrieval specialist] --> C[Safety rules, code] --> D[Drafter] --> V[Verifier]
    V -->|work order| A[Human approval]
    V -->|answer only| E[End]
```

```bash
uv run python scripts/ask.py "What must be done before anyone works on the converter cabinet?" --asset WT-02
```

- Obligations, values and steps are shown as quotes, checked word for word against the cited passage and widened to whole sentences (ADR-015). Model summaries are labelled unverified, and a work order with any unquoted step is withheld whole.
- This shows the words are in the source, not that the source applies to the equipment or that nothing is missing.
- For a job request the model suggests a task type, a person confirms it, and code builds the work order from the approved procedure (ADR-016). The procedures are fictional test data.
- Every terminal result and approval request says the guidance is not a turbine manufacturer's procedure.
- A work order stops for approval. Confirming a task and approving need a signed token with that scope, and the name recorded comes from the token (ADR-026). Nothing is sent or submitted.
- Model calls and tokens are budgeted per request, and errors end the run without a draft.

On 23 development scenarios run 3 times, 69 of 69 runs passed every check. Faults were fixed against these scenarios, so this is not an accuracy figure; see `docs/success-criteria.md` and `docs/testing-strategy.md`. The model verifier can still pass unsupported summaries, so human approval remains necessary.

The checkpointer is in memory. The project owner has judged 9 answer pairs blind and found answers under both reasoning settings often incomplete (ADR-028).

On 100 held-out scenarios, run once, 92 passed every automated check. That was before the drafter moved to low reasoning (ADR-028), so it does not describe the current version.

## Data

Synthetic records and openly licensed documents only; no customer data. See `docs/data-licences.md`.

## Licence

The code is MIT licensed (see `LICENSE`). Documents and datasets keep their own licences: see `docs/data-licences.md`.

## Search at scale

On 1,000,000 synthetic vectors on a laptop, HNSW kept recall@10 at 1.00 with p95 under 1 ms, against 98 ms for exact search. FAISS only, and synthetic data makes recall optimistic: see [docs/scale-benchmark.md](docs/scale-benchmark.md). The design for multi-terabyte data is in [docs/large-scale-retrieval.md](docs/large-scale-retrieval.md); it is not built.

## Deployment

Nothing is running now. On 2026-12-30 the Vision Inspector and the MCP server were deployed to Cloud Run from Terraform, checked, and destroyed ([what ran](evidence/deployment/phase1-run.md), [plan and price estimate](docs/deployment-plan.md)). The workflow itself has not been deployed.

To repeat it (creates paid resources in your own project):

```bash
export TF_VAR_project=<project>
uv run python scripts/download_blades.py
uv run python scripts/dev_token.py --subject deployer --audience turbine-mcp   # creates the key set
terraform -chdir=deploy/terraform init
terraform -chdir=deploy/terraform apply -target=google_artifact_registry_repository.images
gcloud auth configure-docker europe-west1-docker.pkg.dev
bash deploy/build_and_push.sh europe-west1-docker.pkg.dev/<project>/turbine-phase1 <tag>
terraform -chdir=deploy/terraform apply -var tag=<tag>
uv run python scripts/smoke_deployment.py --vision-url <url> --mcp-url <url>
# take a console screenshot of the services before the next command
terraform -chdir=deploy/terraform destroy -var tag=<tag>
```
