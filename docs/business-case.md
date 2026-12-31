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

## Why a workflow, and where agents come in

Gathering evidence follows the same steps every time, so the core is a fixed workflow: models plan, search, draft and check within it, and code decides the order. For safety work a predictable path is easier to test and defend than free-form agent routing. Agent-to-agent delegation is used where it earns its place: a separate Vision Inspector service with its own model and failure modes. For a job, a person confirms the task type and code fetches the approved procedure. Safety rules, sensor calculations and approval stay as ordinary code; the sensor tool is built but the workflow does not call it yet.

## How the case would be tested

| Question | Measure | Today |
|---|---|---|
| Is a needed hazard missed? | Required hazards flagged in agent scenarios | 54 of 55 across 100 held-out scenarios, one run, automated checks only |
| Can the answer be trusted? | Citations valid; claim support checked by a person | Validity measured; one person has reviewed a few development answers and found them often incomplete. No systematic check of claim support |
| Is time saved? | Timed tasks with and without the copilot | Not measured |

## Risks

| Risk | Mitigation |
|---|---|
| Unsupported or invented findings | Safety content quoted word for word; model summaries labelled unverified and checked; human approval. Image findings below a confidence of 0.6 are marked, but confidence is not calibrated |
| A required step is left out of a job | Work order steps come from the approved procedure in code; no procedure means no work order |
| The right procedure is not shown | Matched procedures are shown even without an answer. An independent spot check found most were missed before this was fixed; on 60 fresh questions it was shown for 40 of 48, with none wrong and nothing shown for all 12 where none applies. That is below the 90% threshold, so the feature is not accepted |
| The wrong procedure is used | A person confirms the task type; only the approved version in force is fetched. A person can still confirm the wrong one. Beside an answer to a question, the match is not confirmed and says so |
| Over-reliance on the draft | Nothing is sent; gaps are stated |
| Guidance used outside its scope | General UK safety guidance is not a turbine manufacturer's procedure, and every response carries that notice. The mock procedures are fictional test data |
| Licence breach | Pinned sources with recorded licences; exclusions documented |
| Model retirement or cost change | Model IDs in configuration; evaluation rerun before switching |
