# Runbook

Written 2026-12-31 by Claude from the code and the recorded tests. No operator has used it on a real incident, and nothing is deployed. The service owner role is simulated.

## Run and stop

| Task | How |
|---|---|
| Start the web API | `docker compose -f compose.postgres.yaml up -d`, set `AUTH_ISSUER`, `AUTH_JWKS`, `DATABASE_URL`, then `uv run python scripts/run_api.py` |
| Start the Vision Inspector | `uv run python scripts/run_vision_service.py` |
| Start dashboards and alerts | `docker compose -f compose.observability.yaml up -d`, set `OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318` for each service, open Grafana on port 3000 |
| Is it up? | `GET /health` returns `{"status": "ok"}`. It does not test the model service |
| **Switch it off** | Stop the API process. There is no feature flag. Waiting requests stay in Postgres |
| Manual fallback | The engineer uses the approved procedure and the site's own safety process. A work order is raised by hand |

## What normal looks like

Planning, query writing and embedding take about a second or less. On the F9 run of 2026-12-31 drafting took a median of about 10 s and checking 3 s; on a slow afternoon the same day drafting took 30 to 47 s. Limited results should be rare. The normal-day check passed once, on 2026-12-31 (drafting median 13 s, checking 7 s), and the full-answer run that followed had 92 of 100 answered in full. One evening is not a baseline.

## Alerts

Alerts show in Grafana only. **Nobody is notified**: no contact point is set.

| Alert | Likely cause | What to do |
|---|---|---|
| Model service is rate limiting | `429`: quota reached | Check the quota and request rate. Retries are already bounded. Do not raise the time budget |
| Model calls are timing out or erroring | Slow or failing service | Look at "Model attempts by role and result". Check the provider's status page. Limited results are the expected behaviour |
| A circuit breaker opened | Three failures in a row on one step | It retries itself after 30 s. If it stays open, treat as an outage and tell users results are limited |
| Many results are limited | An outage, or a fault of ours | "Limited results by step and cause". A cause that is an error type, not a code or `timeout`, is a bug: stop and investigate |
| Requests are failing | A step with no fallback, or a spent budget | Read the event log for the request's trace ID. Switch off if unexplained |
| Model spend is high | Heavy use, or a loop | Check the request rate. The cap per request is USD 0.25. Switch off if unexplained |

## Incidents

| Incident | Steps |
|---|---|
| A wrong or unsafe step shown | Switch off. In the procedure's file under `data/procedures/`, set `"status": "superseded"` (no other word: an unknown status stops **every** procedure loading), restart, and confirm it is no longer offered. CI will then fail, because a test requires one approved version of each job: that is expected until a corrected version is approved. Record what was shown, to whom and the trace ID |
| A token or the development signing key exposed | Stop the services. Delete the key under `.auth/`, create a new one with `scripts/dev_token.py`, restart. Old tokens then fail. There is no way to revoke a single token |
| A Google credential exposed | Revoke it in the Google account, then check the billing report |
| Personal data found in a record or log | Stop adding to it, find every copy (Postgres, logs), delete, and record it. There is no deletion call yet |
| A bad release | Revert the merge commit and restart. Waiting requests remain in Postgres |

## Before destroying any cloud deployment

Take a console screenshot, then `terraform destroy`, the same day. Check the billing report the next day.

## Drills

| Date | Drill | Result |
|---|---|---|
| 2026-12-31 | Withdraw a procedure (on a copy) | `superseded`: no longer offered, other five unaffected. `withdrawn`: all procedures failed to load |
| 2026-12-31 | Replace the signing key (temporary keys) | Old token refused without a restart; new token accepted |
| 2026-12-31 | Model service failing (F7, local) | Limited results; three alerts fired |

## Not covered

No on-call rota, notification, backup or restore test, or disaster recovery. Rollback was exercised once, on the deployment of 2026-12-31.
