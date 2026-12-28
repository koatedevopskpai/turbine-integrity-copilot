# Data and licence register

> Draft register; pin exact documents and verify licences before downloading or committing derived data.

| Dataset | Source | Licence | Notes |
|---|---|---|---|
| WTBD wind turbine blade defects | Figshare DOI `10.6084/m9.figshare.30210175` | CC BY 4.0 | 1,065 UAV images, six defect classes, Pascal VOC boxes; check official split for near-duplicate leakage |
| CARE to Compare v6 telemetry | Zenodo record `https://zenodo.org/records/15846963` (DOI `10.5281/zenodo.15846963`) | CC BY-SA 4.0 | ~5.5 GB zip; 95 datasets, 36 turbines, 3 farms; use `Avg` signals; timestamps anonymised; attribute and share alike |
| Public wind safety / O&M documents | TBD pinned list | Check each | Pin exact URLs, versions and licences before ingest |
| Synthetic work orders / incidents | Own | Own | Synthetic only; mark clearly |

## Rules

- Download scripts include attribution and provenance; raw data is excluded from git.
- Do not pair images and telemetry as if from the same real asset: state that the pairing is constructed.
- Do not claim real customer data or real operational outcomes.
