# Deployment plan and price estimate

**Status: Phase 1 was run and destroyed on 2026-12-30 ([evidence](../evidence/deployment/phase1-run.md)). Phase 2 was run and destroyed on 2026-12-31 ([evidence](../evidence/deployment/phase2-run.md)); two pass checks failed.**

## Aim

A short, disposable deployment that shows the services running with their token checks, built from code, then destroyed. It is evidence, not a production system.

## Phase 1: the two services that already exist

| Part | Google Cloud | Notes |
|---|---|---|
| Vision Inspector | Cloud Run | Container exists (about 480 MB) |
| MCP tools over HTTP | Cloud Run | Needs a Dockerfile |
| Images | Artifact Registry | Built locally, then pushed |
| Public key set (JWKS) | Secret Manager | The signing key stays on the laptop |
| Model calls | Vertex AI, `eu` | Through a service account; no key file |
| Infrastructure | Terraform | One command to create, one to destroy |

Region: `europe-west1`, a Cloud Run tier 1 region. Each service: minimum 0 instances, maximum 1, its own service account with only the roles it needs.

**Code changes made for it:** the MCP server accepts its public host name and refuses others; the deployed Vision Inspector image carries three sample images (CC BY 4.0, with attribution).

**Result:** a valid token got an answer from each service; missing, expired and wrong-service tokens were refused; one trace ID appeared in both services' logs; `terraform destroy` removed all 17 resources. Console screenshots were taken on a second run the same day and are in the evidence file. The APIs it enabled stay enabled.

**Required on every run:** a console screenshot of the running services, taken before `terraform destroy`, with the project ID, project number and account address removed.

## Phase 2: the workflow itself

**Status: deployed once and destroyed.** Access control, restart, rollback and the image connection passed. The scenario check and the load test failed because model calls were too slow ([results](../evidence/deployment/phase2-run.md)). The load rules below were updated afterwards (ADR-049); the recorded failure stands under the rule it was run against.

Nothing in `workflow.tf` is created unless `workflow = true`. It needs `db_password`, `vision_token` and `mcp_token`, passed as `TF_VAR_` environment variables, and the first apply without a `tag` creates the image repository.

The workflow is a command-line program that keeps its state in memory. Phase 2 makes it a service that several people can use, where a pending approval survives a restart.

### Parts

| Part | Google Cloud | State today |
|---|---|---|
| Web API: ask, read, confirm, approve | Cloud Run | New code |
| Postgres checkpointer | Cloud SQL `db-f1-micro` | New code and a new dependency |
| Workflow container | Artifact Registry | New Dockerfile, added to the image scan |
| Vision Inspector and MCP server | Cloud Run | Built in Phase 1 |
| Secrets: database password, public keys, service token | Secret Manager | Partly built |
| Trace export | Cloud Trace | Not yet tried; optional |

### Web API

| Call | Scope needed | Returns |
|---|---|---|
| `POST /requests` | ask | An answer, a refusal, or what it is waiting for |
| `GET /requests/{id}` | read | The same, for its owner or a person who may confirm or approve it |
| `POST /requests/{id}/confirm` | confirm | The result after the task type is confirmed |
| `POST /requests/{id}/approve` | approve | The recorded decision. Nothing is sent anywhere |

- Every call needs a signed token for the workflow. The name recorded comes from the token.
- Each request has an owner. Someone else gets "not found". This is tested first, after the flaw found between the agents.
- Calls are limited per client, using the existing limiter, and request bodies are limited in size.
- Calls wait for the result. The slowest runs took about 47 seconds at the 95th percentile, within Cloud Run's time limit.

### Decisions to make before building

| Decision | Proposed | What it costs you |
|---|---|---|
| How the workflow signs in to the Vision Inspector and MCP server | A service token issued on the laptop for each deployment, valid for 8 hours (the most the token script allows), held in Secret Manager | It expires and must be reissued. A real system would use a managed identity |
| May the person who confirms also approve | No. The API refuses it | The demonstration needs two tokens |
| How long requests are kept | Deleted with the database when the deployment is destroyed | Nothing is retained as evidence except screenshots and logs without question text |

### Limits that interact

The deployed workflow is **one client** to the other two services, whoever is using it. All users together would get 10 image inspections a minute and 100 a day, and 60 tool calls a minute, about 8 requests a minute at 7 calls each. That is enough for this exercise if the load test is paced at 6 requests a minute, about 17 minutes for 100. A real system would pass the user's identity through.

### Done when

| Check | Pass |
|---|---|
| Calls without a valid token or scope | All refused |
| One client reading another's request | Refused |
| Restart between the question and the approval | The approval still completes |
| The 21 development scenarios without an injected image, through the API | No scenario that passes on the command line fails |
| A request with an image | The Vision Inspector's result comes back |
| 100 question requests, 4 at a time, started no faster than 6 a minute | p95 time to result 60 s or less; at least 99% full or limited; no limited result with weaker hazards; no limit caused by a fault of this system ([pass marks](success-criteria.md#designing-for-a-bad-day-pass-marks-sponsor-decision-2026-12-31), ADR-049) |
| 30 job requests, paced the same | Every stage 60 s or less; all 30 full or limited; every approval check passes |
| Share answered in full (reported, not part of the load pass) | 90% or more, read only if the normal-day check passed that day |
| Roll back to the previous revision | Traffic served by it, then moved forward |
| Destroy | Terraform reports all resources removed, and the billing report is checked the next day |

The console screenshot is taken before destroying.

### Order of work

1. **Build and test locally.** API and checkpointer, with Postgres in Docker. No cloud spend. Needs `langgraph-checkpoint-postgres` and its Postgres driver from PyPI, and the official Postgres image.
2. **Deploy, test, capture and destroy in one day.** Needs a separate approval to spend.

### Time limit, set by the project owner

The deployment is destroyed on the day it is created, and is never left running overnight.

- Deploy only when there is time to finish and destroy in the same sitting.
- Destroy even if a check fails. Fix it locally and deploy again another time.
- Confirm afterwards that no Cloud SQL instance or Cloud Run service from this deployment remains.

Nothing destroys it automatically. If the sitting is interrupted, running `terraform destroy` is the first task on return.

### Option: a five-day run for stage 9

Not planned. It would show operation over several days: daily checks, incident practice and a restore from backup. Cloud services would cost about USD 4 in place of 1, plus model calls, with public addresses open for longer.

**Condition set by the project owner:** it may run only if an automatic teardown is built first, which deletes the environment when the deadline is reached without anyone's help. The teardown must be shown to work on a short deadline before the five days start.

### Run order on the day

Run once against Google Cloud on 2026-12-31. That run is in `evidence/deployment/phase2-checks.json`; `scripts/check_deployment.py` now writes `evidence/deployment/checks-<date>.json`.

```bash
export TF_VAR_project=<project> TF_VAR_workflow=true
export TF_VAR_db_password=$(python -c "import secrets; print(secrets.token_hex(24))")   # once per day
t() { uv run python scripts/dev_token.py --subject turbine-workflow-service --hours 8 "$@"; }
export TF_VAR_vision_token=$(t --audience turbine-vision --scope vision:inspect)
export TF_VAR_mcp_token=$(t --audience turbine-mcp --scope documents:read --scope records:read)

cd deploy/terraform && terraform apply                      # repository and database; billing starts
gcloud auth configure-docker europe-west1-docker.pkg.dev    # once; changes your Docker settings
../build_and_push.sh <repository output> <tag>
terraform apply -var tag=<tag>                              # services
cd ../..

uv run python scripts/check_deployment.py access --url <workflow_url>
uv run python scripts/check_deployment.py image --url <workflow_url>
uv run python scripts/check_deployment.py pause --url <workflow_url>
gcloud run services update turbine-workflow --region europe-west1 --update-env-vars RESTARTED=1
uv run python scripts/check_deployment.py resume --url <workflow_url>
uv run python scripts/check_deployment.py scenarios --url <workflow_url>
uv run python scripts/check_deployment.py load --url <workflow_url>            # about 17 minutes
uv run python scripts/check_deployment.py jobs --url <workflow_url>            # about 5 minutes

gcloud run revisions list --service turbine-workflow --region europe-west1
gcloud run services update-traffic turbine-workflow --region europe-west1 --to-revisions <first>=100
uv run python scripts/check_deployment.py access --url <workflow_url>
gcloud run services update-traffic turbine-workflow --region europe-west1 --to-latest

# Console screenshot now, then:
cd deploy/terraform && terraform destroy -var tag=<tag>
gcloud sql instances list
gcloud run services list
```

The 6 image scenarios are not run over HTTP, because they inject fixed findings. Citation and history checks are not possible over HTTP, because a reply carries no evidence list. The `image` check covers the connection to the Vision Inspector, not its accuracy.

## Price estimate (USD)

Infrastructure prices were read from Google Cloud's public pages on 2026-12-29 and 2026-12-31, and are estimates, not a quote.

| Item | Price | Free allowance on the page |
|---|---|---|
| [Cloud Run](https://cloud.google.com/run/pricing), request-based, tier 1 | $0.000024 per vCPU-second; $0.0000025 per GiB-second; $0.40 per million requests | 180,000 vCPU-s, 360,000 GiB-s, 2 million requests a month |
| [Artifact Registry](https://cloud.google.com/artifact-registry/pricing) | about $0.10 per GiB-month | first 0.5 GiB |
| [Secret Manager](https://cloud.google.com/secret-manager/pricing) | $0.06 per active version a month | |
| [Cloud SQL](https://cloud.google.com/sql/pricing) `db-f1-micro` | $0.0105 an hour; SSD about $0.17 per GiB-month; idle public address $0.01 an hour | |
| [Cloud Trace](https://cloud.google.com/stackdriver/pricing) | $0.20 per million spans | first 2.5 million |

The Cloud SQL prices are those shown first on the page and may differ in `europe-west1`. Check them in the pricing calculator before deploying. The shared-core machine has no service level agreement.

| Phase 2 infrastructure | At most one day |
|---|---|
| Cloud SQL with 10 GiB | about $0.55 |
| Cloud Run, images and secrets | under $0.50 |
| **Total** | **about $1** |

Model calls use the [Vertex AI prices](https://cloud.google.com/vertex-ai/generative-ai/pricing) from 2027-01-01, when `gemini-3.8-flash` doubles. A development request cost $0.016 at the 2026 price, so at most about $0.031 from 2027.

| Model calls | Estimate |
|---|---|
| 21 scenarios through the API | about $0.65 |
| 100-request load test | about $3.10 |
| 30-job load test | about $0.90 |
| Smoke tests and repeats | about $1 |
| **Total** | **about $6** |

**Expected total: about $7. Suggested limit: $20**, with a budget alert at $10. An alert warns; it does not stop spending. Not included: tax, exchange rates and network egress. Free allowances are shared with everything else on the billing account.

## Risks

- **The service URLs are public.** The application checks tokens, but an unauthenticated request still starts an instance. A maximum of 1 instance bounds it. Cloud Run's own access control can be added in front, using a separate header; not yet tried.
- **Tokens come from the development issuer,** so the deployment does not show real sign-in.
- **A forgotten Cloud SQL instance keeps billing.** Destroy the same day, then check the billing report the next day.
- **The database holds question text and names** while it exists. Use only made-up questions.
- **Terraform state holds the database password.** It stays on the laptop and is ignored by git.
- **No AWS.** The role asks for AWS ideally; this plan does not show it.
