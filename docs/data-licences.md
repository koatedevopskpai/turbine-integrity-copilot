# Data and licences

## Documents (in the repository)

Eleven documents, pinned by URL and SHA-256 in `corpus/sources.toml`. Attribution is in `data/corpus/ATTRIBUTION.md`.

| Group | Count | Licence |
|---|---|---|
| HSE safety guidance | 4 | Open Government Licence v3.0 |
| Wind Energy Science articles | 2 | CC BY 4.0 |
| Open-access articles via Europe PMC | 4 | CC BY 4.0 |
| Operations and maintenance review (McMorland et al., TU Delft repository) | 1 | CC BY 4.0 |

Only text is extracted; images are not copied.

## Excluded

| Source | Reason |
|---|---|
| HSE HSG253 (safe isolation) | The PDF says "All rights reserved" |
| HSE INDG422 (lifting equipment) | The PDF excludes commercial reuse |
| OSHA wind energy pages | The site refused automated download, and no licence statement was confirmed |

### Turbine manuals

No manufacturer manual with a clear redistribution licence has been found. A second review reported the following as needing permission; their terms were not independently checked here.

| Source | Reported position |
|---|---|
| Sandia SWiFT Wind Turbine Manual (SAND2016-0746) | "Unlimited Release", but redistribution needs permission |
| Wind Empowerment Maintenance Manual v3.2.1 | No explicit open licence |
| Manufacturer PDFs for small turbines | No open licence |

## Gaps in coverage

No turbine manufacturer manual, no lifting or isolation procedure and no wind-specific safety guidance.

## Synthetic records

`data/corpus/work_orders.jsonl`: 30 work orders and 10 incidents, hand-written for this project. Assets and events are fictional.

## Planned, not yet downloaded

| Dataset | Source | Licence |
|---|---|---|
| WTBD blade images | Figshare `10.6084/m9.figshare.30210175` | CC BY 4.0 |
| CARE to Compare v6 telemetry | Zenodo `10.5281/zenodo.15846963` | CC BY-SA 4.0 |

## Blade images

- **WTBD**, "Multiclass Dataset for Intelligent Detection of Wind Turbine Blade Defects Using Drone Imagery", [doi:10.6084/m9.figshare.30210175](https://doi.org/10.6084/m9.figshare.30210175), CC BY 4.0. 1,065 images, six classes, two annotators.
- Downloaded by `scripts/download_blades.py` with a checksum; not committed.
- Some images have patched-over areas, and some show whole turbines. They are not images of the fictional assets.

## Committed telemetry

`data/telemetry/` holds a small adapted subset of CARE to Compare wind farm A, shared under CC BY-SA 4.0 with attribution and a list of changes in `data/telemetry/LICENCE.md`. The code licence does not apply to it.
