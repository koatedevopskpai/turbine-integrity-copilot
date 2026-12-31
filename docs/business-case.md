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

## Plan to meet the procedure threshold

Status: plans proposed on 2026-12-31; none built or measured when the targets below were set. Plan A was then tried and missed its targets ([result](success-criteria.md#plan-a-development-result-2026-12-31-missed)); plans B to D have not been tried.

The threshold is no wrong procedure, at least 90% of expected procedures shown and at least 90% correct declines, on at least 60 fresh cases. The one fresh run showed 40 of 48 (at least 44 needed), none wrong, and 12 of 12 declines ([success criteria](success-criteria.md)).

### Why the 8 were missed

Seven ended with no answer and one was answered. None showed a procedure. A matched procedure is shown even without an answer, so the cause in each case is that the supervisor model gave no task type. The run did not record the supervisor's plan, so this was first inferred from the code; a later development run of the 8 confirmed that no task type was chosen for any of them.

Reading the 8 against the procedures also shows weaknesses in the questions. This does not change the result: the run failed under the rules fixed before it.

| Row | Question is about | What the reading shows |
|---|---|---|
| 5, 34, 35 | Rescue briefing before the permit; rotor and yaw lock-out; who records storm clearance | The procedure covers it, at least in part. The supervisor is given only job titles, which do not mention these. Row 34 could also be the yaw job |
| 11, 47 | Sign-off before opening; fault data before resetting | The job is not named, so a person could also need to ask which one |
| 23, 37 | Reusing a module; false lightning-monitor alarms | The expected procedure does not mention it |
| 30 | Rescue arrangement for rope access | The expected procedure covers rope access but not rescue |

### Plans

| Plan | Change | For | Against |
|---|---|---|---|
| A. Tell the matcher what each job contains | Give the supervisor a short scope for each job, generated from the approved procedure's steps, in place of its title alone | Small change; stays correct when a procedure changes | May start matching questions that have no procedure |
| B. Use a stronger model for planning | Move the supervisor from `gemini-3.5-flash-lite` to `gemini-3.8-flash` | One configuration change | Costs more per request and may be slower; changes all planning, so every scenario is rerun |
| C. Separate matching step | Search the procedure steps for candidates, then have a model choose one or none | Matches on content, and records why | More code and another model call |
| D. Ask the person | When a question is about doing a job and no job is clear, ask which one | Suits ambiguous questions; a person decides, as for work orders | A pause counts as a failure under the current rule, so the rule must be changed and agreed before the next run; more work for the user |

Lowering the threshold to fit the result is not one of the plans.

### Order of work

1. Record the supervisor's plan in evaluation runs, and confirm the cause above.
2. Try A, then B, one at a time, so each effect is known.
3. If both together still fall short, build C.
4. If C falls short, adopt D, and record it as a decision with the changed scoring rule.

Each change is checked against the targets below. Development results do not count towards acceptance.

Separately, if users need the missing content (rows 23, 30 and 37), a new procedure version adds it. That changes what the system holds, not how well it matches.

### Targets

Set by the project owner in the sponsor role on 2026-12-31, before any development run, and fixed for this round. A plan that misses them is not adjusted to fit; the feature stays built, not accepted.

**Development**, for every plan: one fixed version, run three times, and every run must pass.

| Measure | Target |
|---|---|
| Wrong procedure shown | None |
| Expected procedure shown, on the 60 | At least 46 of 48 |
| Correct declines, on the 60 | At least 11 of 12 |
| 20 spot-check questions | No worse than 16 of 17 shown, none wrong, 3 of 3 declines |
| Agent scenarios | No scenario that passed all three baseline runs fails an answer or check (baseline: `eval/experiments/procedure-matching.json`, 79 of 81) |
| Average cost per request | At most USD 0.015, at 2026-12-30 prices |
| Response time | Typical at most 10 s; slowest 5% at most 45 s |

Cost and response time are measured on the 60, the baseline they were set against (stated by Claude before the first development run). The scenarios do more work per request: their baseline is already 46.6 s typical.

A service error fails its row in any run of the 20 or the 60. In the scenarios it is recorded separately and is not counted as a new failure.

**Plan by plan**

| Plan | Also required |
|---|---|
| A. Job contents | Job descriptions generated from the approved procedures, not written by hand |
| B. Stronger model | All scenarios rerun; the model recorded in the results |
| C. Matching step | Records why it chose a job, or none |
| D. Ask the person | A separate decision record first. "Shown" includes being offered as a choice. At most three jobs plus "none of these", and no steps before the person picks. Asks on at most 9 of the 48 job questions. Asking where no procedure applies counts as a failed decline. Response time excludes the person's reply. A pause is accepted only when the expected job is offered, and only in future runs |

### Acceptance after the change

- A new set of at least 60 questions, written by someone other than the builder. The 60 already run cannot be used again.
- Before it is frozen, someone checks that each question names its job or has a clear signal for it, and that its procedure holds what is asked.
- One run, with no reruns. A service error fails its row.
- No wrong procedure, at least 44 of 48 expected procedures shown and at least 11 of 12 correct declines.
- At least 85% of the correctly shown procedures hold what was asked (41 of 48 if all are shown), judged by a person and not by Claude, which built the feature. "Partly" counts as no, and the judge is recorded.

A full run of 60 cost USD 0.52 on 2026-12-30. Plan B, and any price change, would alter that.
