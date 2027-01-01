# turbine-integrity-copilot

An assistant for wind-turbine maintenance. It searches safety guidance and work history, has a separate agent inspect blade images, applies safety rules in code, and drafts a cited answer or work order that a person must approve. Nothing is ever sent or submitted.

Python, LangGraph and Gemini on Vertex AI.

**Status:** finished on 2027-01-01 and no longer maintained. It is a working prototype on public and mock data. It is not a production system and there is no client. Maintenance procedures are fictional test data, and the blade inspection is not accurate enough to make decisions with.

## What it shows

| Area | What is built |
|---|---|
| Agents | A fixed LangGraph workflow with model-call, token and cost budgets; a Vision Inspector as a separate service over A2A 1.0 |
| Retrieval | BM25 and embeddings combined by rank fusion, with citations; sharded search and a benchmark at 1,000,000 synthetic vectors |
| Grounding | Obligations, values and steps appear only as quotes that code finds in the cited source; work orders are built by code from an approved procedure, and how-to questions show the matching one |
| Tools | Five read-only MCP tools over stdio and HTTP, with a scope per tool and an audit line per call |
| Reliability | Retries that are logged, not hidden in the client library; a 60-second time budget; a circuit breaker; a clearly marked limited reply when a model step fails ([decision records 38 to 44](docs/decisions.md)) |
| Security | Signed, expiring tokens for confirmation, approval, MCP and the vision service (development issuer, no identity provider) |
| Operations | OpenTelemetry traces, a local Grafana dashboard and estimated cost per request; the workflow and two services deployed to Cloud Run from Terraform, then destroyed; the load test failed |

## How a request flows

```mermaid
flowchart TD
    Q[Question] --> S[Supervisor]
    S -->|image| I[Vision Inspector, A2A]
    S --> T{Job request?}
    I --> T
    T -->|yes| C[Person confirms task type] --> R[Retrieval]
    T -->|no| R
    R --> H[Safety rules, code] --> D[Drafter] --> V[Verifier]
    V -->|work order| A[Person approves]
    V -->|answer| E[End]
```

It is one workflow with model steps inside it, not a group of free-running agents: a predictable path is easier to test for safety work. The Vision Inspector is the one separate agent.

## Results

Every figure has limits; [success criteria](docs/success-criteria.md) gives them in full.

| Measure | Result | Read it as |
|---|---|---|
| Full answers, 100 requests | 92 full, 4 limited, 4 unexpected, none failed; p50 17 s, p95 51 s. **Passed** the 90% bar | Run once, locally, on repeated development questions. Full means the expected outcome, not a judged answer |
| Every model call forced to fail | 100 questions and 30 jobs all got a limited reply; no stage over 21 s. **Passed** | Local. A limited reply is source passages and safety rules, not an answer |
| A third of drafting calls forced to fail | Jobs **passed**. Questions failed, then **passed** on a second run | The scoring was changed after the first run was seen, and would have passed it ([decision record 46](docs/decisions.md)) |
| Held-out agent scenarios | 92 of 100 passed every automated check, run once | Automated checks, not a person judging answers. Measured on an earlier version (ADR-029) |
| Development scenarios | 79 of 81 runs passed | Optimistic: faults were fixed against these. One run hit a service error; one question went unanswered |
| Procedure matching, 60 fresh questions | Expected procedure shown for 40 of 48, no wrong one, 12 of 12 correct declines. **Failed** the 90% bar | Run once. Questions written by the project owner with an AI tool's help |
| Retrieval, 54 development queries | Evidence in the top five for 94% | AI-drafted labels, partly reviewed; held-out set not run |
| Blade inspection, 161 held-out images | Macro F1 0.61, against 0.93 for a second human annotator | Not good enough to act on. No healthy blades in the data |
| Time and cost per request | p50 21 s, p95 82 s, about USD 0.015 | 46 earlier development runs; the 100-request run above was quicker. Cost is at 2026 prices: the main model's price doubled on 2027-01-01 |
| Vector search, 1,000,000 vectors | HNSW recall@10 1.00, p95 under 1 ms, against 98 ms exact | Synthetic data on a laptop, FAISS only ([benchmark](docs/scale-benchmark.md)) |

A blind review of answer pairs found answers **often incomplete**, and some misleading. Answers now also show the approved procedure where one matches. An independent check of 20 questions first found the expected one for only 4 of 17; after a fix it was 16 of 17 on the same questions, and 40 of 48 on fresh ones ([decision records 28 to 30](docs/decisions.md)).

## What is not built

- A running deployment, a user interface and an identity provider. The [web API](#web-api) has been deployed once, briefly.
- A latency target met when deployed: the deployed load test reached a p95 of 238 s against 60 s ([run](evidence/deployment/phase2-run.md)). It ran before the reliability work and was not rerun.
- Use of sensor data in the workflow. The sensor tool exists, but on two datasets ending in a fault its flags missed the failing part.
- A person's check of the procedure shown beside an answer: a model matches it, and it can match the wrong one.
- Redaction of names and addresses (email addresses, phone numbers, National Insurance numbers and postcodes are removed from typed text), and security testing by anyone independent. Injection tests, a dependency audit and an image scan run ([threat model](docs/threat-model.md)).
- Multi-terabyte operation, pgvector or Qdrant. There is a [design](docs/large-scale-retrieval.md), not a system.
- Anything on AWS or Kubernetes.

Status of every requirement: [requirements](docs/prd.md).

## Try it

Requires Python 3.13+ and [uv](https://docs.astral.sh/uv/).

**Without any cloud account** (tests, lint and retrieval scores, using committed embeddings):

```bash
uv sync --extra dev
uv run pytest
uv run ruff check .
uv run python scripts/evaluate.py --retriever hybrid   # or bm25, dense
```

**With Google Vertex AI** (paid model calls): copy `.env.example` to `.env`, set `GOOGLE_CLOUD_PROJECT`, and sign in with `gcloud auth application-default login`.

```bash
uv run python scripts/ask.py "What must be done before anyone works on the converter cabinet?" --asset WT-02
uv run python scripts/ask.py "Investigate the yaw fault" --asset WT-01 --job   # reaches confirmation even if planning fails
```

A job request such as `"Raise a work order for the blade erosion" --asset WT-01` also stops for a person to confirm the task and approve, which needs a token (below).

## Tokens

Confirmation, approval, MCP over HTTP and the Vision Inspector accept only signed (RS256) tokens with the right issuer, audience, expiry and scope. For local use:

```bash
uv run python scripts/dev_token.py --subject planner --audience turbine-workflow --scope task:confirm --scope work_order:approve
```

It prints `AUTH_ISSUER` and `AUTH_JWKS` to set, then the token. **This is not a sign-in:** anyone who can read `.auth/` can be anyone.

| Audience | Scopes |
|---|---|
| `turbine-workflow` | `requests:ask`, `requests:read`, `task:confirm`, `work_order:approve` |
| `turbine-mcp` | `documents:read`, `records:read`, `safety:read`, `procedures:read`, `telemetry:read` |
| `turbine-vision` | `vision:inspect` |

## Web API

The workflow as a service, with its state in Postgres, so a pending approval survives a restart. Every call except `/health` needs a token for `turbine-workflow`, and the person who confirms a task cannot approve it.

| Call | Scope |
|---|---|
| `POST /requests` | `requests:ask` |
| `GET /requests/{id}` | `requests:read` (your own), or a confirm or approve scope |
| `POST /requests/{id}/confirm` | `task:confirm` |
| `POST /requests/{id}/approve` | `work_order:approve` |

```bash
uv sync --extra api
export POSTGRES_PASSWORD=<choose one>
docker compose -f compose.postgres.yaml up -d
export DATABASE_URL=postgresql://turbine:$POSTGRES_PASSWORD@127.0.0.1:5433/turbine
export AUTH_ISSUER=urn:turbine:dev-issuer AUTH_JWKS=.auth/jwks.json   # written by dev_token.py
uv run python scripts/run_api.py
```

## Blade inspection over A2A

```bash
uv run python scripts/download_blades.py
# terminal 1, with AUTH_ISSUER and AUTH_JWKS set
uv run python scripts/run_vision_service.py
# terminal 2, with VISION_AGENT_URL=http://127.0.0.1:8801 and VISION_AGENT_TOKEN from dev_token.py
uv run python scripts/ask.py "What damage is on this blade?" --image 0
```

If the service is unavailable, the answer says so and asks for a person to inspect. No findings are invented.

## Tools over MCP

`search_documents`, `search_work_orders`, `check_safety_policy`, `get_approved_procedure` and `get_sensor_window`. There is no write tool.

```bash
uv run python scripts/run_mcp_server.py                    # stdio, for a local client
uv run python scripts/ask.py "..." --mcp stdio             # the workflow's searches over MCP
```

For HTTP, set `AUTH_ISSUER` and `AUTH_JWKS` and run with `--transport http`.

## Traces, logs and cost

```bash
docker compose -f compose.observability.yaml up -d
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318 uv run python scripts/ask.py "..."
```

Grafana is at http://127.0.0.1:3000 (anonymous access, bound to this machine only). One trace ID covers the workflow, vision service and MCP tools. Event logs go to `logs/events.jsonl` without question text or names. Costs are estimates from `config/prices.toml` and leave out vision and embeddings. The alert rules below are local and notify nobody, and there is no cloud export.

| | |
|---|---|
| ![Dashboard](evidence/screenshots/dashboard.png) | ![One trace across three services](evidence/screenshots/trace.png) |

## Operating it

[Runbook](docs/runbook.md), [data protection and retention](docs/data-protection.md) and [threat model](docs/threat-model.md). The local dashboard has six [alert rules](observability/alerts.yaml), shown here under a forced outage. They notify nobody, and nothing is deployed.

![Alerts under a forced outage](evidence/screenshots/alerts.png)

## Deployment

Nothing is running now. On 2026-12-31 the workflow API, its database, the Vision Inspector and the MCP server were deployed to Cloud Run from Terraform, checked and destroyed. Access control, restart and rollback passed; the scenario check and load test failed because model calls were too slow: [what ran](evidence/deployment/phase2-run.md), [first run](evidence/deployment/phase1-run.md), [plan and price estimate](docs/deployment-plan.md).

<details>
<summary>To repeat it (creates paid resources in your own project)</summary>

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

</details>

## Where things are

| Path | Contents |
|---|---|
| `src/turbine_integrity_copilot/` | The workflow (`agents/`), retrieval, vision service, MCP tools, authentication and tracing |
| `scripts/` | Ask a question, run services, build data, evaluate and benchmark |
| `tests/` | Offline tests, run in CI with lint and retrieval regression checks |
| `docs/` | [Business case](docs/business-case.md), [requirements](docs/prd.md), [success criteria](docs/success-criteria.md), [decisions](docs/decisions.md), [testing strategy](docs/testing-strategy.md) |
| `eval/` | Labelled queries, scenarios and every recorded result |
| `evidence/` | Deployment, dashboard and model-check evidence |
| `config/` | Model names and prices |
| `corpus/`, `data/` | Pinned source list, text corpus, mock procedures, telemetry |
| `deploy/`, `observability/` | Terraform and the dashboard |

## Data and licence

Synthetic records and openly licensed public data only; no customer data. The code is MIT licensed (see `LICENSE`). Documents and datasets keep their own licences: see [data licences](docs/data-licences.md).
