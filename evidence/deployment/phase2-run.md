# Phase 2 deployment run, 2026-12-31

The workflow API, its Cloud SQL database, the Vision Inspector and the MCP server were deployed to Cloud Run from Terraform (images built from commit `567054e`), checked and destroyed the same day, in about 1 hour 40 minutes.

**Result: the deployment worked, but two of the pass checks failed.** The model service was too slow that day for the load test, and one scenario failed for the same reason.

The pass checks ran while model calls were much slower than in most earlier local runs. Successful drafter calls had a median of 40 s. 32 of 99 drafter calls and 11 of 50 verifier calls ended with `504`; 28 of those drafter calls and all 11 verifier calls ended at about the client's 180 s deadline. The cause of the slowdown was not established. This run does not show the system's capacity under normal provider conditions, and its failed checks remain failed.

Scripted results: [phase2-checks.json](phase2-checks.json). It holds no service address and no model text.

## Pass checks

The rules were written in the [deployment plan](../../docs/deployment-plan.md) before the run and have not been changed.

| Check | Result |
|---|---|
| Calls without a valid token or scope | **Passed.** All refused, also on the rolled-back revision |
| One client reading another's request | **Passed.** Not found |
| Restart between the question and the approval | **Passed.** Approved afterwards by a second person; a second approval refused |
| 21 development scenarios through the API | **Failed.** 20 passed; `sc-07` passes on the command line and failed here, because the drafter call ended with `504` |
| A request with an image | **Passed on the second attempt.** The first ended with `504` after 88 s and reported the inspection as unavailable |
| 100 requests, 4 at a time | **Failed.** 58 completed, 41 ended with a model service error, 1 connection was dropped. p50 111 s, p95 238 s, against a limit of 60 s |
| Roll back and forward | **Passed.** Traffic moved to the first revision and back |
| Destroy | **Passed, after one manual step.** No service, database, secret, repository, service account or role binding remains |

The billing report has not been checked yet.

## Model calls

From the services' logs, all three services, whole run.

| Role | Calls | Ended with 504 | Median time of successful calls | Longest |
|---|---|---|---|---|
| Supervisor | 124 | 0 | 0.6 s | 0.9 s |
| Retrieval | 99 | 0 | 0.6 s | 0.8 s |
| Drafter | 99 | 32 | 40 s | 167 s |
| Verifier | 50 | 11 | 26 s | 144 s |

- Most failed drafter and verifier calls ended at about 178 s, just under the client's 180 s deadline, so the deadline cut off calls that had not finished. These are not simply errors at the provider's end. Four drafter calls ran longer, 207 to 275 s, before failing.
- Why the calls were so slow is not established. The single-request scenario run was slow too, so the load test's 4 parallel requests do not explain all of it. No rate-limit (`429`) response was seen in the results.
- **Correction, added 2026-12-31 after the run:** the client library was retrying `429`, `500`, `502`, `503` and timeouts inside each call, without logging them. So rate limits or other faults may have occurred and been hidden, and the longer calls probably include retries. The absence of a visible `429` is not evidence that there was none (ADR-039).
- A failed call did not crash anything: the request came back marked `failed` with the reason.
- The dropped connection left no server-side error in the logs. Its cause is unknown.

## Faults found and fixed

| Fault | What happened | Fix |
|---|---|---|
| The workflow started before the other services were public | It connects to the MCP server as it starts, was refused by Cloud Run and exited | Terraform now waits for the public-access grant. The second apply succeeded; a fresh deployment with the fix has not been run |
| No registry sign-in for the region | The first push was refused | The sign-in step is now in the run order |
| Destroy could not delete the database or its user | Connections were still open | Removed both from the Terraform state and destroyed the instance. Both are now marked to be left to the instance's deletion; validated, not yet run |

## Cost

The logged model cost is USD 0.96 at 2026 prices. It leaves out embeddings and whatever is billed for calls that timed out. Infrastructure for under two hours is estimated at well under USD 1. The limit was USD 20.

## Screenshots

Taken while the services were running. The console header is cropped off. The database's "high priority" flag is the missing backup policy, left off for a same-day database.

![Cloud Run services](phase2-cloud-run.png)

![Cloud SQL instance](phase2-cloud-sql.png)

## What this does not show

Real sign-in (tokens came from the development issuer), a sustained service level, recovery from backup, or anything about image accuracy.
