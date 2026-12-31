# Dashboard and trace screenshots

Captured 2026-12-29 from the local Grafana (ADR-023), after one blade request run over A2A and MCP and six image scenarios. Trace `3226b06e6969007551f3b7337efd61fc`.

- `dashboard.png`: the "Turbine copilot" dashboard.
- `trace.png`: one request across three services.

Seven requests: the latency figures are too few to describe performance.

## Dashboard panels and alerts under a forced outage

Captured 2026-12-31 from the local Grafana, after two runs of 14 questions with every model call forced to fail (F7, no paid calls). No tokens or cost show because no model replied.

- `dashboard-resilience.png`: attempts, breaker events and limited results by cause.
- `alerts.png`: the six alert rules; three firing. No one is notified: no contact point is set.
