# Deployment plan and price estimate

**Status: Phase 1 was run and destroyed on 2026-12-30 ([evidence](../evidence/deployment/phase1-run.md)). Phase 2 is proposed only.** Prices were read from Google Cloud's public pages on 2026-12-29 and are estimates, not a quote.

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

The workflow is a command-line program. Deploying it needs real new code:

| Part | Google Cloud |
|---|---|
| Web API for asking, confirming and approving | Cloud Run |
| Postgres checkpointer, so a pending approval survives a restart | Cloud SQL (smallest shared-core) |
| Trace export | Cloud Trace (not yet tried with this code) |

## Price estimate (USD)

Unit prices used:

| Item | Price | Free allowance on the page |
|---|---|---|
| [Cloud Run](https://cloud.google.com/run/pricing), request-based, tier 1 | $0.000024 per vCPU-second; $0.0000025 per GiB-second; $0.40 per million requests | 180,000 vCPU-s, 360,000 GiB-s, 2 million requests a month |
| [Artifact Registry](https://cloud.google.com/artifact-registry/pricing) | about $0.10 per GiB-month | first 0.5 GiB |
| [Secret Manager](https://cloud.google.com/secret-manager/pricing) | $0.06 per active version a month | |
| [Cloud SQL](https://cloud.google.com/sql/pricing) `db-f1-micro` | $0.0105 an hour; SSD about $0.17 per GiB-month | |
| [Cloud Trace](https://cloud.google.com/stackdriver/pricing) | $0.20 per million spans | first 2.5 million |

The Cloud SQL figures are the page's default region and may differ in Europe. Check them in the pricing calculator before Phase 2.

For one week, assuming 500 requests of about 40 seconds on 1 vCPU and 1 GiB:

| | Phase 1 | Phases 1 and 2 |
|---|---|---|
| Cloud Run | $0 within the free allowance (about $0.50 without it) | $0 to $1 |
| Images and secrets | under $0.50 | under $0.50 |
| Cloud SQL with 10 GiB | none | about $2.20 (about $9.40 if left a month) |
| **Infrastructure** | **under $1** | **about $3** |

Model calls are the larger cost and depend on use:

| Calls | Now | From 2027-01-01 |
|---|---|---|
| 500 workflow requests (measured $0.016 each on development scenarios) | about $8 | about $17 |
| 100 blade images (about $0.0035 each, from the test run) | about $0.35 | about $0.70 |

Phase 1 alone runs no workflow requests unless they are sent from the laptop.

**Suggested limit: $30 for the whole exercise**, with a billing budget alert at $10 and $25. An alert warns; it does not stop spending. Not included: tax, exchange rates and network egress. Free allowances are shared with everything else on the billing account.

## Risks

- **The service URLs are public.** The application checks tokens, but an unauthenticated request still starts an instance. A maximum of 1 instance bounds it. Cloud Run's own access control can be added in front, using a separate header; not yet tried.
- **Tokens come from the development issuer,** so the deployment does not show real sign-in.
- **A forgotten Cloud SQL instance keeps billing.** Destroy after the evidence is captured, then check the billing report the next day.
- **No AWS.** The role asks for AWS ideally; this plan does not show it.
