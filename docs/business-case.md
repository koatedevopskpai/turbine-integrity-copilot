# Business case

An illustrative portfolio project on synthetic and public data. There is no client, and every figure below is an assumption.

## Problem

Before attending a turbine, an engineer may need safety guidance, the asset's work history, inspection images and sensor trends. These sit in different places, and a missed item can mean a wasted visit or an unsafe job.

## Users

Field engineers, maintenance planners, asset-integrity engineers and the people who approve work.

## Proposed value (assumed, not measured)

| Assumption | Value used for illustration |
|---|---|
| Time to gather evidence by hand, per job | 45 minutes |
| Time with the copilot, including checking citations | 15 minutes |
| Jobs per week per site | 20 |
| Time released per site per week | 10 hours |

The case rests on the first two rows, which nothing here measures. A real engagement would time them before building.

## Why agents, and where not

Choosing which evidence to gather varies by question, which suits an agent. Safety rules, telemetry calculations and approval do not vary and stay as ordinary code.

## Risks

| Risk | Mitigation |
|---|---|
| Unsupported or invented findings | Citations, claim checks, low-confidence escalation, human approval |
| Over-reliance on the draft | Nothing is sent; gaps are stated |
| Guidance used outside its scope | General UK safety guidance is not a turbine manufacturer's procedure, and the output must say so |
| Licence breach | Pinned sources with recorded licences; exclusions documented |
| Model retirement or cost change | Model IDs in configuration; evaluation rerun before switching |
