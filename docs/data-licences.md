# Data and licences

## Documents (in the repository)

Ten documents, pinned by URL and SHA-256 in `corpus/sources.toml`. Attribution is in `data/corpus/ATTRIBUTION.md`.

| Group | Count | Licence |
|---|---|---|
| HSE safety guidance | 4 | Open Government Licence v3.0 |
| Wind Energy Science articles | 2 | CC BY 4.0 |
| Open-access articles via Europe PMC | 4 | CC BY 4.0 |

Only text is extracted; images are not copied.

## Excluded

| Source | Reason |
|---|---|
| HSE HSG253 (safe isolation) | The PDF says "All rights reserved" |
| HSE INDG422 (lifting equipment) | The PDF excludes commercial reuse |
| OSHA wind energy pages | The site refused automated download, and no licence statement was confirmed |

## Gaps in coverage

No turbine manufacturer manual, no lifting or isolation procedure and no wind-specific safety guidance.

## Synthetic records

`data/corpus/work_orders.jsonl`: 30 work orders and 10 incidents, hand-written for this project. Assets and events are fictional.

## Planned, not yet downloaded

| Dataset | Source | Licence |
|---|---|---|
| WTBD blade images | Figshare `10.6084/m9.figshare.30210175` | CC BY 4.0 |
| CARE to Compare v6 telemetry | Zenodo `10.5281/zenodo.15846963` | CC BY-SA 4.0 |
