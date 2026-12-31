# Data protection and retention

Written 2026-12-31 by Claude. **This is not a data protection impact assessment** and no data protection specialist has reviewed it. The project uses public, synthetic and mock data only; no client data has been processed.

## What is held

| Data | Where | Personal data possible | Proposed retention | Enforced today |
|---|---|---|---|---|
| Question, asset ID, answer, approval record | Postgres (web API), memory (command line) | Names or addresses typed into a question; the approver's and confirmer's token subjects | 90 days; approval records as the client's work rules require | No |
| Event logs | Local files, or the platform's logging | Trace IDs and counts; no questions or passages | 30 days | No |
| Metrics and traces | Local Grafana stack | None intended | The stack's own defaults | No policy set |
| Images | Sent to the Vision Inspector and Vertex; not stored by the workflow | Faces, number plates | Not stored | Metadata is removed; image content is not |
| Sent to Vertex AI (`eu`) | Questions, passages, images | As above | Under the project's terms with Google | Not reviewed |

Retention periods are proposals. **Nothing deletes data on a schedule**, and there is no deletion or access request route.

## Accepted limits

Accepted by the project owner as sponsor (a simulated role) on 2026-12-31, for demonstration and development only. Review by **2027-01-31**, or before any real data, whichever comes first.

| Limit | Effect | What would close it |
|---|---|---|
| No real identity provider | Whoever holds the development key can be anyone | Connect the client's identity provider |
| Names and addresses are not removed | They can reach storage and Vertex | Ask what people type, then test local recognition on examples |
| Pillow dependency exception | One known advisory, not reachable as the code stands (`dependency-audit.md`) | Upgrade when a fixed release exists |

## Needed before real data

A data protection impact assessment, a lawful basis and retention schedule agreed with the data owner, per-user access to records, deletion and access routes, and the provider's data terms reviewed.
