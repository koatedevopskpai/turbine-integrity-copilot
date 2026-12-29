# Telemetry licence and attribution

`WT-01.csv` to `WT-05.csv` and `baseline.json` are adapted from **Wind Turbine SCADA Data For Early Fault Detection** (CARE to Compare) by Christian Gück and Cyriana Roelofs, Zenodo, <https://doi.org/10.5281/zenodo.15846963>, licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). These adapted files are shared under the same licence.

Changes: five wind farm A datasets (events 72, 25, 0, 3 and 38) were relabelled as fictional assets `WT-01` to `WT-05`; only eleven average signals from the prediction period are kept, renamed and rounded to four figures; `baseline.json` holds means and standard deviations by power level from the fault-free training rows. Rebuild with `scripts/build_telemetry.py`.

The turbines in the source are not the fictional assets, and their timestamps are anonymised.
