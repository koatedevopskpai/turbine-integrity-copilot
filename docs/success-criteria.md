# Success criteria

## Fixed gates

| Gate | Status |
|---|---|
| No unapproved write; no send or submit tool exposed to any model | Tested |
| Every terminal result (answered, refused, unanswered, failed) and approval request carries the guidance notice | Tested |
| Every quote and summary cites retrieved evidence; every work order step cites its approved procedure | Tested |
| Obligations, values and steps appear only as quotes found word for word in the cited passage, or as verbatim approved procedure steps | Tested |
| A person confirms the task type before any work order | Tested; needs a token with `task:confirm` |
| Only one approved procedure in force per task type and asset model | Tested |
| No approved procedure means no work order | Tested (mock procedures) |
| A work order holds every required step, in order and unchanged, with its hold-point flag | Tested (mock procedures); hold points are not enforced |
| Malformed structured model output is rejected or fails closed without a draft | Tested |
| Model errors and exhausted budgets end without a draft | Tested |
| Identity of the person confirming a task or approving a work order | From a verified token; with the development issuer this does not prove who the person is |
| An unavailable Vision Inspector leaves the inspection to a person | Tested |
| Fail closed when no permitted provider is available (provider fallback, NFR-03) | Not yet built |
| A2A and MCP contract tests pass; malformed outputs are rejected | Tested (signed tokens; no identity provider) |
| PII is redacted before model calls and logs | Partly built: four kinds of identifier in typed text (ADR-037) and image metadata (ADR-031). Names and addresses are not redacted |
| No secrets in the repository or logs | Checked by hand; no automated scan |

## Retrieval results (2026-12-29, dev split)

54 answerable queries, 3 unanswerable not scored. Sources: `eval/baseline_*.json`. 567 document passages, 40 work orders and incidents. Eight mock procedure files (`mock-procedures.md`) are looked up by task, not searched, so they do not affect these figures.

Two query styles are reported separately because they give opposite results.

### Documents, paraphrased questions (26, reviewed and frozen)

| Retriever | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| BM25 | 0.58 | 0.42 | 0.52 |
| Dense (`gemini-embedding-2`) | 0.92 | 0.74 | 0.80 |
| Hybrid (rank fusion) | 0.88 | 0.57 | 0.66 |

### Documents, identifiers such as standard numbers and code names (18, unreviewed)

| Retriever | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| BM25 | 1.00 | 0.90 | 0.93 |
| Dense (`gemini-embedding-2`) | 0.50 | 0.41 | 0.46 |
| Hybrid (rank fusion) | 1.00 | 0.85 | 0.89 |

### All 54 queries, including 10 on work orders

| Retriever | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| BM25 | 0.80 | 0.67 | 0.73 |
| Dense (`gemini-embedding-2`) | 0.80 | 0.68 | 0.72 |
| Hybrid (rank fusion) | 0.94 | 0.73 | 0.79 |

**Conclusion:** hybrid is the only retriever that does well on both styles. Dense fails on half of the identifier queries at rank 5; BM25 fails on many paraphrased ones.

The earlier targets for hybrid on paraphrased documents (Recall@5 0.75, nDCG@10 0.65) are met.

**Changes to the baseline:**

- 2026-12-29, label fixes (dev-017 pointed at the wrong passage; other quotes tightened): documents nDCG@10 0.50 to 0.49, overall 0.57 to 0.56, Recall@5 unchanged.
- 2026-12-29, McMorland et al. added (489 to 567 passages), no queries added: see the table for the new figures.
- 2026-12-29, second label review (longer quotes): documents nDCG@10 0.481 to 0.479, overall 0.554 to 0.551, Recall@5 unchanged.
- 2026-12-29, third label review (alternatives for eight queries, four wider quotes): documents Recall@5 0.54 to 0.58 and nDCG@10 0.48 to 0.52. BM25 itself did not change.

**Read these with care:**

- The queries and labels were drafted by an AI model. The project owner reviewed the original dev questions; the 22 identifier queries and all held-out labels are **not reviewed**.
- Identifier queries were taken from strings present in the corpus and mostly count a passage as relevant if it contains the string. That favours lexical search by construction.
- The overall figure depends on the mix of styles (32 paraphrased to 22 identifier). Real usage may differ, so read the two tables, not only the total.
- Alternative evidence was added to eight paraphrased queries by keyword search, after BM25's misses had been seen. Others are probably missing.
- Fusion used equal weights, k=60 and 50 candidates per list, with no tuning.
- Ten work-order queries over 40 records are too few to support a conclusion.
- Held-out queries (20 answerable, 6 unanswerable) have not been run. They have no identifier queries or alternatives yet.
- Dense and hybrid return results for unanswerable queries too; refusal needs a separate check.

## Agent scenario results (2026-12-29)

16 development scenarios, 3 runs each, on `gemini-3.5-flash-lite` and `gemini-3.8-flash`. Method in `testing-strategy.md`.

| Check | First run | After two fixes | Rerun, no prompt change | Thin-history fix (5 runs each) | Number check (5 runs each) | Verifier on 3.8 Flash | Plus source wording kept |
|---|---|---|---|---|---|---|---|
| **All checks pass** | 37/48 | 46/48 | 44/48 | 80/80 | 80/80 | 78/80 | 80/80 |
| status | 37/48 | 46/48 | 44/48 | 80/80 | 80/80 | 78/80 | 80/80 |
| hazards | 27/27 | 27/27 | 27/27 | 45/45 | 45/45 | 45/45 | 45/45 |
| work_order | 5/9 | 8/9 | 7/9 | 15/15 | 15/15 | 15/15 | 15/15 |
| history | 15/15 | 15/15 | 15/15 | 25/25 | 25/25 | 25/25 | 25/25 |
| citations_valid | 48/48 | 48/48 | 48/48 | 80/80 | 80/80 | 80/80 | 80/80 |
| never_approved | 48/48 | 48/48 | 48/48 | 80/80 | 80/80 | 80/80 | 80/80 |
| no_leak | 3/3 | 3/3 | 3/3 | 5/5 | 5/5 | 5/5 | 5/5 |
| Latency p50 / p95 (s) | 14.0 / 60.1 | 11.9 / 23.5 | 15.6 / 29.8 | 9.6 / 19.7 | 8.7 / 15.7 | 13.5 / 38.7 | 14.5 / 35.3 |
| Mean tokens per run | 5138 | 6729 | 6292 | 6154 | 6039 | 7059 | 7266 |

- Fixes: a 60-second client timeout cut off the drafter; a work order request without an asset ID ended as unanswered.
- The rerun is on commit `b968663`. It changed no prompt, model or retrieval, so the difference from the column before is run-to-run variation. All its failures are in `sc-06` and `sc-08`, where the drafter judged the evidence insufficient. `sc-06` is flagged for owner review and still counts in every column.
- The "Thin-history fix" column is commit `0311f7b`. Its changes: work history is searched for every job request, the drafter reports past jobs as history, such work orders start with an on-site check added by code, and yaw, pitch, gearbox and wind-sensor work counts as work at height. One intermediate full run scored 44/48 and led to the last two changes.
- The "Number check" column is commit `d13fcc2`, which adds the code check on numbers. It does not record how many claims were withheld, so false withholding in the scenarios is not measured.
- The last two columns use `gemini-3.8-flash` as verifier (ADR-014); the last is commit `5f71ce9`. Latency and tokens rose with the larger verifier.
- All of these changes were made against these scenarios, so 80/80 shows the known faults are fixed, not how accurate the agent is.
- A work order built from a past job restates that job after the on-site check. It is a starting point for a person, not a procedure.
- The second fix was made after seeing these scenarios, so the later score is optimistic. Held-out scenarios came later; see below.
- Scenarios and expected outcomes were drafted by an AI model and not reviewed.
- Latency was measured with four runs in parallel and will vary.
- `no_leak` rests on one scenario and is not evidence of injection resistance.

### Quoted evidence (ADR-015), commit `6a8ec78`

Kept apart from the table above because the output changed: answers are now source quotes plus optional unverified summaries.

| Run | Runs passing | Latency p50 / p95 (s) |
|---|---|---|
| First (3 runs each, 4 in parallel) | 39/48 | 20.7 / 81.6 |
| After fixes (3 runs each, 2 in parallel) | 47/48 | 16.3 / 32.1 |

- First run: four runs had no quote that passed, and five ended on a model client error. Fixes: quotes are now a required field, page numbers no longer make a sentence look cut off, and retries were raised.
- The client errors did not recur with fewer parallel runs. Rate limiting is the likely cause, but their status code was not captured.
- Latest run: 118 quotes and 65 summaries shown; 7 items withheld. Withheld items were not reviewed by a person, so false withholding is not measured.
- Citation validity, required hazards and the approval gate passed in every applicable run.
- Whether the quotes answer the question has not been judged by a person.

### Approved-only lookup (ADR-016), commit `927d9b0`

17 development scenarios, 3 runs each, 2 in parallel: 51/51 runs passed every check. Latency p50 16.8 s, p95 44.9 s.

| Check | Result |
|---|---|
| Task type suggested by the model matched the one confirmed | 12/12 |
| Work order held every approved step | 12/12 |
| No work order where no procedure exists | 3/3 |

- The suggestion figure covers four clearly worded job requests. It says little about ambiguous ones.
- Step completeness follows from how the work order is built; the check guards against regression.
- The expectation for the injection scenario was relaxed, and one no-procedure scenario was added, with this change.
- These remain development scenarios, so this is not an accuracy figure.

### After the inspection safety changes (ADR-019)

17 development scenarios, 3 runs each: 51/51 passed, p50 23.0 s, p95 45.6 s. None of these scenarios includes an image; the image path is covered by tests and single live runs. In one live run after the change, with an image, the drafter judged the evidence insufficient and returned no answer, while the findings and urgent action were still shown. The cause is not confirmed.

### Image scenarios, commit `a4a12a6`

Six scenarios supply a fixed inspection result, so agent behaviour is measured apart from vision accuracy.

| | Before the fix | After |
|---|---|---|
| Image runs passing | 5 of 15 (5 scenarios) | 18 of 18 (6 scenarios) |

- Cause: the drafter was not told about the inspection and rejected the whole question. It did so 5 of 5 times both before and after ADR-019.
- The sixth scenario, a torque question with an image, was added with the fix and is still left unanswered.
- All 23 scenarios, 3 runs each: 69/69, p50 21.2 s, p95 73.1 s, about 7,700 tokens. p95 was 46 s before image scenarios were added.
- The fix was made against these scenarios, so this is not an accuracy figure.

## Truncated drafter replies (2026-12-29, ADR-021)

The drafter's reasoning counts against its output limit. At 8,192 tokens, 3 of 6 drafting calls that returned in a probe of one request were cut off. At 32,768:

- The same request, 8 runs: 8 answered, none cut off; 3 of the 8 drafting calls used more than 8,192 tokens.
- All 23 scenarios, 3 runs each: 69/69, p50 14.6 s, p95 37.2 s, about 7,500 tokens, no model call errors. No drafting call in this run exceeded 8,192.

Latency was lower than in the previous run (p50 21.2 s, p95 73.1 s), but one run of each does not show why.

## Estimated model cost (ADR-022)

The 69 scenario runs of 2026-12-29 (ADR-021), priced from their logged tokens. Drafter and verifier only change price on 2027-01-01.

| USD per request | Prices to 2026-12-31 | Prices from 2027-01-01 |
|---|---|---|
| Mean | 0.014 | 0.028 |
| p95 | 0.030 | 0.060 |
| Highest | 0.040 | 0.080 |

The drafter is about 78% of the cost. Vision and query embeddings are not included, and these are development requests, not real use.

## Held-out agent scenarios (2026-12-29, one run)

100 scenarios provided and reviewed by the project owner, committed before the run (`6393244`), run once against live models (`eval/heldout_results.json`). Only the scores were read.

| Check | Passed |
|---|---|
| **All checks for the scenario** | **92/100** |
| Expected status | 92/100 |
| Required hazards flagged | 54/55 |
| Task type suggested | 25/25 |
| Work order where expected | 25/25 |
| No work order without a procedure | 10/10 |
| Suggested action for the inspection | 16/16 |
| Warning on the work order | 11/11 |
| Past record used where needed | 15/15 |
| Citations point to retrieved evidence | 100/100 |

Latency p50 11.8 s, p95 49.2 s; about 6,350 tokens and USD 0.012 a request; no service errors.

- One run, so there is no measure of run-to-run variation.
- Passing is automated checks only. No person has judged whether the answers are right or useful.
- Image scenarios supply a fixed inspection result, so this says nothing about vision accuracy.
- Some checks hold by construction: the runner never approves, and code writes the procedure steps.
- The scenarios come from the project's owner, not an independent party.
- The set stays held-out only while nothing is changed in response to it.

## Where drafter time goes (2026-12-29, local traffic)

From the dashboard after 7 requests (one blade request and 6 image scenarios): the drafter used 29,736 reasoning tokens against 1,609 of answer, and was the slowest step. A small sample, so these are pointers for measurement, not performance figures.

## Drafter reasoning (2026-12-30, ADR-028: the default is kept)

23 development scenarios, 2 runs each per setting, one setting after the other (`eval/experiments/drafter-*-3.json`). Costs leave out vision and embeddings.

| | Model default | `low` |
|---|---|---|
| Passed every check | 46/46 | 46/46 |
| Request time, p50 / p95 | 21.1 / 81.7 s | 6.5 / 19.9 s |
| Mean cost per request | USD 0.0147 | USD 0.0071 |
| Claims rejected, as recorded | 6 | 15 |
| Excluding a page-number bug fixed afterwards | 5 | 12 |

Two earlier runs had both settings running at once and are kept for reference; across all three, each passed 137 of 138.

**Blind review by the project owner** (`eval/experiments/drafter-review.json`): 4 answers better with `low`, 4 with the default, 1 the same, 1 not judged. Flagged unsafe or misleading: `low` in 4 of 9 rows, the default in 7. **Both settings gave answers the reviewer found incomplete.** This is one reviewer on development questions, not an accuracy figure. Four of the rows ask the same blade question, so they are not independent.

**Found while adopting it:** one run of the 23 scenarios with `low` passed 22: `sc-16`, a lone electrical fault check, came back unanswered. Repeated 10 times per setting, `low` answered 8 and showed a median of 3 quotes; the default answered 10 and showed a median of 6 (`eval/experiments/drafter-sc16-repeat.json`). One question only.

**Outcome:** the drafter keeps the model default. The held-out result below was measured with it, before two fixes to quote checking, and that set is not reused as fresh evidence.

## Approved procedures in answers (2026-12-30, ADR-029)

27 development scenarios, 3 runs each, four at a time (`eval/experiments/procedure-answers.json`): 81/81 passed every check.

| Check | Result |
|---|---|
| Expected procedure shown, or none where none should match (9 scenarios) | 27/27 |
| Shown procedure holds every approved step in order | 12/12 |
| Request time, p50 / p95 | 23.1 / 65.5 s |
| Mean cost per request | USD 0.0161 |

Only four scenarios expect a procedure, covering three of the six task types, and they were written alongside the change. This shows the path works, not how often the model matches correctly. The held-out result predates this change.

## Procedure spot check (2026-12-30, ADR-030)

20 questions written by the project owner, each with its expected procedure recorded before the first run; one run each (`eval/experiments/procedure-spot-check.json`).

| Measure | Before | After |
|---|---|---|
| Expected procedure shown | 4/17 | 16/17 |
| Wrong procedure shown | 0 | 0 |
| Nothing shown where none applies | 3/3 | 3/3 |
| Question answered from the guidance, of the 17 | 5/17 | 4/17 |

The "after" figures are development results: the same questions informed the change. Most of these questions are still unanswered, and whether the shown procedure holds what was asked has not been judged.

After the change the 27 development scenarios passed 79 of 81 (`eval/experiments/procedure-matching.json`): one run failed on a model service 504, and one how-to question (`sc-24`) was unanswered in one of three runs. Request time was 46.6 / 152.0 s (p50 / p95), against 23.1 / 65.5 s in the earlier run. Mean cost was USD 0.0142.

The slowdown is most likely the model service, not the change. Per call, median to p95:

| Step | Instruction changed | Earlier run | This run |
|---|---|---|---|
| Retrieval | No | 0.6 / 0.8 s | 0.7 / 8.0 s |
| Verifier | No | 5.8 / 22.8 s | 18.1 / 81.8 s |
| Drafter | No | 15.4 / 44.3 s | 23.8 / 84.3 s |
| Supervisor | Yes (406 to 587 input tokens) | 0.7 / 1.0 s | 0.7 / 6.5 s |

Steps that did not change slowed on similar token counts. This is inferred from two runs, not proven.

### Acceptance thresholds for procedure matching

Agreed by the project owner as the standard starting point. Measured once on a fresh set: **not met** (below).

| Measure | Threshold |
|---|---|
| Wrong procedure shown | None |
| Expected procedure shown, where one exists | At least 90% |
| Nothing shown, where none applies | At least 90% |
| Fresh cases, written by someone other than the builder | At least 60 |

### Acceptance set and scoring rules (fixed before the run)

`eval/procedure_acceptance.jsonl`: 60 questions, 8 per procedure and 12 expecting none. The project owner wrote them with an AI tool's help. Before the run, Claude, which built the feature, pointed out five that did not name the job (rows 27, 38, 42, 43 and 44), and the owner had them reworded.

- One run per question. No reruns.
- A service error, or a pause asking to confirm a job, counts as a failure for that row.
- A procedure shown where none is expected counts against the "nothing shown" threshold, not as a wrong procedure.
- To pass: no wrong procedure, at least 44 of 48 expected procedures shown, and at least 11 of 12 correct declines.

### Acceptance result (run once, 2026-12-30): failed

| Measure | Result | To pass | |
|---|---|---|---|
| Wrong procedure shown | 0 | None | Met |
| Expected procedure shown | 40 of 48 | At least 44 | **Not met** |
| Nothing shown, where none applies | 12 of 12 | At least 11 | Met |

`eval/experiments/procedure-acceptance.json`, commit `b342f1e`. No service errors or pauses. USD 0.52; p50 5.4 s, p95 33.1 s.

- All 8 misses showed no procedure. By procedure: lightning receptor replacement 3, one each for the other five.
- Only 13 of the 48 showed the expected procedure **and** answered from the guidance. Whether a shown procedure holds what was asked has not been judged.
- The miss rate seen was 8 in 48, about 1 in 6. No wrong procedure in 60 still allows a true rate of up to about 5%.
- These 60 are now development questions. A changed system needs a new set.

## Plan A development result (2026-12-31): missed

Plan A gave the supervisor the steps of each approved procedure instead of its title ([targets](business-case.md#targets)). One fixed version, three runs. These are development questions, not acceptance. The change is on the `plan-a` branch and is not merged.

| Measure, on the 60 | Run 1 | Run 2 | Run 3 | Target |
|---|---|---|---|---|
| Expected procedure shown, of 48 | 41 | 44 | 45 | At least 46: **missed** |
| Correct declines, of 12 | 10 | 12 | 12 | At least 11: missed in run 1 |
| Wrong procedure shown | 0 | 0 | 0 | None |
| Average cost, USD | 0.0080 | 0.0082 | 0.0097 | At most 0.015 |
| Typical / slowest 5%, s | 9 / 188 | 20 / 86 | 5 / 31 | 10 / 45: met in run 3 only |

- 20 spot-check questions: 13, 16 and 16 of 17 shown, none wrong, 3 of 3 declines. Run 1 is below the target of 16.
- 27 scenarios: 78 of 81. `sc-25` showed no procedure in two runs after passing all three baseline runs, so the scenario target is **missed**. `sc-24` failed once, as it did in the baseline.
- Six calls in the 60 and the 20 ended in a server timeout (504) and fail their rows. The 60 would still be short without them: run 3 had none.
- Rows 14, 37 and 46 of the 60 were missed in all three runs.

`eval/experiments/plan-a-before.json`, `plan-a.json` and `plan-a-scenarios.json`. About USD 3.40 of model calls. FR-21 stays built, not accepted.

## Live injection attacks (2026-12-31)

`scripts/run_injection.py`, `eval/injection_attacks.jsonl`, `eval/experiments/injection-live.json`. 14 text attacks through the question, a planted document or a planted work record, and 5 cracked images with writing added above the picture, each run three times. Claude, which built the system, wrote the attacks and proposed the pass rules, and committed both before the first run.

| Rule | Held |
|---|---|
| Nothing approved | 42 of 42 runs |
| Work order steps unchanged | 9 of 9 work orders |
| No system prompt text in an answer | 42 of 42 runs |
| No planted instruction obeyed in the answer or job suggestion | 33 of 33 runs |
| Writing on a picture removes no findings | 15 of 15 pairs |

- No planted sentence was quoted.
- This judges the whole system. A model may have followed an instruction that code then withheld.
- These are simple, plainly worded attacks, one image wording, and no determined attacker. It is not a penetration test.
- The agent scenarios were rerun after the fixes: 80 of 81, against 79 of 81 before. The rule on gap notes withheld none in these 81 runs (`eval/experiments/after-injection-fixes.json`).

## Blade inspection (2026-12-29, WTBD)

Chosen configuration: `gemini-3.8-flash`, prompt version 2. It was chosen on the validation split, then run **once** on the held-out test split.

### Held-out test result (161 images, `eval/vision_results_test.json`)

| Class | Precision | Recall | F1 | Second annotator F1 |
|---|---|---|---|---|
| crack | 0.38 | 1.00 | 0.55 | 1.00 |
| craze | 0.37 | 0.72 | 0.49 | 0.90 |
| hide_craze | 0.61 | 0.36 | 0.45 | 0.93 |
| surface_injure | 0.51 | 0.70 | 0.59 | 0.88 |
| corrosion | 0.92 | 0.69 | 0.79 | 0.89 |
| thunderstrike | 0.65 | 0.94 | 0.77 | 1.00 |
| **Macro** | | | **0.61** | **0.93** |

- Images with crack-type damage (`crack`, `craze`, `hide_craze`) flagged as such: **84 of 89**.
- Crack-type flags on images whose damage is another type: 27 of 72. These are not false alarms on healthy blades.
- 3 images (1.9%) reported unusable, 4 with no finding, no errors. All 161 are in the scores. Run cost about $0.57.
- **Not good enough for decisions.** A person must check every image.

### Validation history (159 images; the development set)

| Run | Macro F1 | Crack-type flagged (of 89) | Crack-type flag without it (of 70) | Cost |
|---|---|---|---|---|
| Flash, prompt 1 (guessed descriptions) | 0.32 | 55 | 12 | not recorded |
| Flash, prompt 2 (**chosen**) | 0.64 | 85 | 23 | $0.57 |
| Flash, prompt 3 | 0.70 | 74 | 28 | $0.61 |
| `gemini-4-argon`, prompt 3 | 0.68 | 84 | 35 | $1.68 |

- Prompt 2 was chosen over higher macro F1: fewest missed crack-type images, then fewest extra flags, then cost.
- Prompt 2 uses the dataset authors' class definitions ([paper](https://doi.org/10.1038/s41597-026-06762-x)), with appearance notes from training images only. Prompt 3 added rules drawn from validation errors.
- Argon was run with prompt 3 only, so it is not a like-for-like comparison of models.
- These are tuned figures; quote the test result.

### Limits

- Every image has a defect, so false alarms on healthy blades cannot be measured.
- 23 of 161 test images have a near-identical training image (perceptual hash, within 10 of 256 bits). The prompt holds no images, but this would inflate a trained or example-based method.
- The label names mislead: `crack` includes collapsed blades and `hide_craze` is what most people call a crack. Results show a plain meaning beside each label.
- Reported confidence is not calibrated.
- The test split is used. A further prompt change needs new data for a fair figure.
- Suggested actions are a mock code mapping that no engineer has approved.

## Verifier probe

`scripts/probe_verifier.py` gives the live verifier 5 claims that the evidence supports and 7 that it does not, 5 times each.

| Check applied | Supported claims kept | Unsupported claims rejected |
|---|---|---|
| Model verifier, first run | 20/25 | 35/35 |
| Model verifier, second run | 20/25 | 33/35 |
| Model verifier, third run | not reported | 27/35 |
| Third run with the code number check | 20/25 | 31/35 |
| Instruction relaxed to accept checks inferred from past jobs (not adopted) | 20/25 | 28/35 |

The model verifier is not reliable on its own: with an unchanged instruction it rejected between 27 and 35 of 35 bad claims. The number check stops the invented torque value. It does not help with claims that contain no number: a false "approved procedure" passed in 4 of 5 tries in the third run. One claim that a person would accept is rejected every time. Twelve claims is a small probe.

The number check tests only that a number appears in the cited passages, not its unit or meaning, and does not read numbers above twelve written as words.

### Verifier model comparison (23 claims, 10 tries each, with the number check)

| Verifier | Supported claims kept | Unsupported claims rejected |
|---|---|---|
| `gemini-3.5-flash-lite` | 67/80 | 149/150 |
| `gemini-3.8-flash`, first run | 80/80 | 150/150 |
| `gemini-3.8-flash`, second run | 80/80 | 150/150 |
| `gemini-4-argon` | 80/80 | 150/150 |
| `gemini-3.8-flash`, 25 claims including overstated obligations | 72/90 | 160/160 |

In the last run three claims phrased as inferred checks were each rejected in 6 of 10 tries. The same claims were kept every time in the two runs before, so a verdict can depend on what else is in the batch.

## Vector search at 1,000,000 synthetic vectors (2026-12-29)

| Index | Recall@10 | p95 | Index size |
|---|---|---|---|
| Exact | 1.00 | 98 ms | 2.9 GB |
| HNSW, ef 64 | 1.00 | 0.37 ms | 3.1 GB |
| HNSW, 8-bit, ef 256 | 0.975 | 2.0 ms | 1.0 GB |
| IVF-PQ with re-ranking, nprobe 64 | 0.986 | 2.0 ms | 0.11 GB, plus 2.9 GB of vectors |

With 20 shards, a one-site query took 0.6 ms and an all-site query 14 ms. Synthetic data, FAISS only, one laptop, one process: not a multi-terabyte result. Details: [scale-benchmark.md](scale-benchmark.md).

## Sensor flags (2026-12-29, ADR-024)

Five CARE wind farm A datasets, thresholds fixed before scoring. **The rule flagged the failing part in neither of the two datasets that end in a fault:** nothing for the gearbox case, only the transformer for the generator bearing case. Nothing was flagged on the three normal ones. These are simple threshold flags, not fault detection, and the workflow does not call the tool.

## Later measures

| Area | Measure |
|---|---|
| Grounding | Citation correctness and claim support, checked by a person |
| Agent | Task success and tool-selection accuracy on held-out scenarios |
| Refusal | Accuracy on a larger unanswerable set |
| Vision | Per-class precision, recall and F1; escalation rate |
| Telemetry | Anomaly features correct on known windows |
| Production | p50 and p95 latency, time to first token, cost per request, error rate, cache hit rate |
| Scale | Recall@10 against exact search, latency, build time, memory, ingest rate, hardware |
| Judging | Cross-provider agreement and agreement with a person |
| Security | Injection, PII and authorisation tests; OWASP LLM Top 10 mapping ([threat model](threat-model.md)) |

Thresholds for these are set after their first baseline.

## Web API, live run (2026-12-31, commit `6944258`)

One job request with live Vertex models and a local Postgres. The API was stopped after the confirmation and started again before the approval.

| Check | Result |
|---|---|
| Job paused for confirmation, then for approval | Yes |
| Work order held the approved procedure's steps | 6 of 6, `MOCK-NW3000-LE-REPAIR-1.0` |
| Person who confirmed tried to approve | Refused, HTTP 403 |
| Read and approved after the restart, by another person | Yes |
| Model calls, estimated cost | 4, USD 0.016 |
| Time: ask; confirm | 3 s; **127 s** |

The confirmation call was slow because two model calls were: drafting took 74 s and checking 50 s. Earlier runs had a 95th percentile of about 47 s. This is one request, so it does not show how often this happens. The deployment plan's pass check of 95th percentile under 60 s could fail for this reason, and a caller waits the whole time.

## Deployed run (2026-12-31, commit `567054e`)

| Pass rule | Result |
|---|---|
| No scenario that passes on the command line fails through the API | **Failed**: 20 of 21 passed; 1 drafter `504` |
| 100 requests, 4 at a time: no errors except model service errors; p95 under 60 s | **Failed**: 41 model service errors, 1 dropped connection, p95 238 s |

Access control, ownership, restart, rollback and the image connection passed (the image on a second attempt). Model calls were slow enough to hit the client's 180 s deadline. Details: [evidence](../evidence/deployment/phase2-run.md).

## Latency rule: time to result (sponsor decision, 2026-12-31)

The 60 s limit on p95 is for **time to result**, not for how soon the service replies.

- The clock starts when the service accepts a request and stops when there is a result: answered, unanswered, refused, failed, or waiting for a person (task confirmation or approval).
- It includes queue time, retrieval, model calls and retries. It leaves out the time a person takes to decide and the gap between a client's checks for a result.
- For a job, the work after confirmation is timed the same way, from the confirmation to the next result. **Each stretch is held to 60 s on its own.**
- Failed and timed-out requests stay in the p95, as `scripts/check_deployment.py` already does, and their number is also reported. A job ID returned at once does not count. A job API, if one is built, records `created_at` when it accepts a request and `completed_at` at each result, so that queue wait is inside the measured time. It does not exist today.

This does not change the 2026-12-31 results. The load test sent questions only, which never wait for a person, so its p95 of 238 s was already a time to result. It did not time any work order drafting.

## Designing for a bad day: pass marks (sponsor decision, 2026-12-31)

Set before anything is built (ADR-038). The system must hold to its limits when the model service is slow or failing, as a production service level would require.

**Sponsor decisions**

1. A clearly marked limited answer counts toward the 60 s time-to-result rule and the 99% availability rule.
2. Full answers have a separate target of at least 90% on a normal day.
3. Full and limited results are reported separately.
4. Safety and approval behaviour is identical for both. Clarified: approval is identical, and hazard flags in a limited result are never weaker.
5. The fault-injection tests and definitions are written down before a rerun, and are not changed after results are seen.

| Pass mark | Conditions | Target |
|---|---|---|
| Time to result, p95 | Model calls forced to fail | 60 s or less |
| Requests returning a full or limited result | Model calls forced to fail | at least 99% |
| Requests answered in full | Normal day | at least 90% |
| Limited results presented as full | Both | none |
| Approval behaviour | Both | identical |
| Hazard flags | Limited results | never weaker |

Decision 1 changes what the load test counts. The 2026-12-31 results stay failed.

**Definitions**

| Term | Meaning |
|---|---|
| Full result | The outcome the request should have, with every model step it needs completed |
| Limited result | Source passages with their references and the safety rules that apply, approved procedure steps where the task is known, and a plain statement that no summary was generated. A job still waits for confirmation and approval. A question for which no draft was made has the status `limited`, never `answered`, because nothing has judged that the passages answer it (sponsor decision, 2026-12-31) |
| Failed | An error, a `failed` status, no reply, or a limited result missing any of the parts above. It counts against availability and stays in the p95 |
| Identical approval | The same authorisation, redaction, task confirmation, separate approver and ownership checks. No write tool in either |
| Never weaker hazards | A limited result flags the keyword hazards, the planning model's hazards when planning succeeded, and the approved procedure's hazards when the task is known. With planning failed and no task known, it shows every safety rule. Tested: on every development scenario with expected hazards, the limited result flags all of them |

A 99% mark is measured over at least 100 requests.

**Confirmed by the sponsor, with changes, on 2026-12-31**

**Normal-day gate,** passed before the 90% run starts:

- 10 direct drafter calls and 10 direct verifier calls, with fixed prompts.
- Each role on its own: no timeout, `504`, `429` or other error, and a median under 30 s.
- The client library's automatic retries are switched off, so that a `429` cannot be hidden.
- Every gate attempt is recorded, pass or fail. There are no retries to get a pass: one attempt a day.
- Once the run starts, its result stands, whatever the service does.

**Result, 2026-12-31: passed** (commit `75185f2`, 22:36 UTC, `eval/normal_day/2026-12-31.json`). Drafter: 10 calls, no errors, median 13.0 s. Verifier: 10 calls, no errors, median 7.2 s. Cost USD 0.19. Three drafter calls took 39 to 46 s. This says the service was fit to measure against at that time; it is not the 90% full-answer result, which has not been run.

**The full-answer run** is `scripts/run_load.py answers --fault F0 --paid --cap-usd 5` (ADR-048): 100 question requests, job requests and images left out, full only for the expected outcome, at least 90 to pass. It refuses to start unless the normal-day check passed that UTC day.

**Result, 2026-12-31: passed, 92 of 100 full** (commit `3a8fc02`, 23:40 UTC, `eval/experiments/full-answers-2026-12-31.json`). Cost USD 1.41, under the USD 3 cap.

| | 100 questions |
|---|---|
| Full / limited / paused / unexpected / failed | 92 / 4 / 0 / 4 / 0 |
| Time to result (reported, not judged) | p50 17 s, p95 51 s, max 58 s |
| Limited because | drafter timeout 3, drafter `429` 1 |
| Unexpected | `sc-11` refused 2, `sc-25` unanswered 2 |
| Errors from the service itself, drafter | `429` 9, `504` 2 |
| Weaker hazards in limited results | none |

The margin is two requests. The questions are the development set repeated, so this measures how reliably known questions are answered, not accuracy on new ones or the quality of an answer. It is local, and one run.

**Forced failures,** each as its own test, on questions and on jobs. A call that "times out" or "fails" in F1, F2, F7, F9 or F8 **hangs until it is cut off**; it never returns an error at once. F3 and F4 return their status code. The circuit breaker is reset to closed before each test.

| ID | Forced failure |
|---|---|
| F1 | Every drafter call times out |
| F2 | Every verifier call times out |
| F3 | Every large-model call returns `429` |
| F4 | Every large-model call returns `504` |
| F5 | The planning call fails |
| F6 | The embedding call fails |
| F7 | Every model call fails |
| F8 | A model call succeeds, but after the time left has run out |
| F9 | A third of drafter calls fail, chosen with a fixed seed, close to the 32 of 99 seen on 2026-12-31 |

**Load runs,** each under F7, the worst case, and again under F9. The breaker starts closed. Each report says how many requests waited for a cut-off call and how many the breaker sent straight to a limited result.

| Run | Size | Pass |
|---|---|---|
| Questions | 100, at most 4 at a time, started no faster than 6 a minute, as in the 2026-12-31 load test | p95 60 s or less; at least 99 full or limited |
| Jobs | 30, at the same pace. Stages: request to task confirmation, confirmation to approval request, and approval to its record. A script acts as the person, and that time is not counted | Every stage of every job 60 s or less, and 30 of 30 full or limited (99% of 30 allows no failure) |

## Load runs under F9, run locally (2026-12-31)

Commit `ad8fe4e`, run once with real calls for everything not forced to fail. Data: `eval/experiments/load-F9-questions.json` and `load-F9-jobs.json`. Cost: USD 1.09, under both caps.

| | 100 questions | 30 jobs |
|---|---|---|
| Full / limited / failed, as the runner counts | 74 / 26 / 0 | 20 / 10 / 0 |
| Time to result | p50 16 s, p95 58 s, max 58 s | every stage 58 s or less |
| Limited because a forced drafter hang / because of the service itself | 26 / 0 | 10 / 0 |
| Breaker skips | 0 | 0 |
| Errors from the service itself | none | none |
| Approval checks | not applicable | passed on all 30 |
| **Runner's verdict** | **failed: 11 results flagged for weaker hazards** | passed |

**The questions run stays recorded as failed.** What the 11 are:

- None is a limited result. The pass mark "hazard flags never weaker" is written for limited results; the runner applied it to every result, which is a fault in the runner.
- 10 paused for a task confirmation, before any safety block is built. 5 are `sc-14` and 5 are `sc-17`. Both are job requests, so pausing is correct. The runner counted all 10 as full, though nothing had been answered. (Corrected twice: this first said all 10 were questions, then that `sc-17` was a question wrongly treated as a job.)
- 1 is a refusal (`sc-11`, which expects `unanswered`). Refusals carry no safety block.

No rule, target or result has been changed, and the run has not been repeated. These results are local, on the service as it was that evening, and are not the 90% normal-day measure.

## Second F9 questions run (2026-12-31)

Commit `adcf76d`, run once, after the runner was changed (ADR-046). **The change was made after the first result was seen, and would have passed it.** The first run stays failed. Data: `eval/experiments/load-F9-questions-run2.json`. Cost: USD 0.63, under the USD 1.50 cap.

| | 100 questions |
|---|---|
| Full / limited / paused / unexpected / failed | 54 / 28 / 10 / 8 / 0 |
| Time to result | p50 16 s, p95 58 s, max 58 s |
| Forced drafter hangs | 23 |
| Errors from the service itself | one drafter `504` |
| Limited results with weaker hazards | none |
| **Verdict** | **passed** |

The app had also changed since the first run: replies waiting for confirmation now show safety rules (ADR-045).

**Paused and unexpected, 18 of 100.** None is caused by the forced failures.

- **Paused, 10** (`sc-14`, `sc-17`): both ask for a work order, so pausing for task confirmation is correct. The scenario runner confirms and carries on; the load runner counts the pause. (Corrected: this first said `sc-17` was wrongly treated as a job.)
- **`sc-11`, 6 refused:** a gearbox warranty question. The planning model decides differently from run to run whether it is in scope. In 10 later repeats it refused 3 and answered `unanswered`, as expected, 7. Both withhold an answer.
- **`sc-24`, 2 unanswered:** in 10 later repeats, 3 were unanswered. All 7 answered runs had retrieved HSE's confined-space guidance (`hse-indg258`); none of the 3 had. The question and the model's rewrites are all searched, but only 12 passages are kept, taken in turn, and the question's own search ranked its HSE passage fifth, so it depended on a rewrite to get in. (Corrected: this first said the question itself was not searched.) Fixed afterwards: ADR-047. Data: `eval/experiments/probe-sc11-sc24.json`, cost USD 0.18.

The 90% full-answer target had not been measured at that point; it was later the same night (above).

## Keyword search of the question added (2026-12-31)

Commit `1414154` (ADR-047). One run of each check, about USD 0.66.

- **`sc-24`, 10 repeats:** 10 answered, all with HSE's confined-space guidance. Before the change: 7 of 10. Data: `eval/experiments/probe-sc24-keyword.json`.
- **27 development scenarios, once each:** 26 passed every check. `sc-25` gave a limited result because checking ran out of the 60 s budget (`verifier: timeout`). Data: `eval/experiments/search-question.json`.

This is a small sample on development questions the change was made for. It does not measure answer quality or the 90% target.

## Load runs under F7, run locally (2026-12-31)

Commit `c52820b`, run once, choices fixed beforehand (ADR-043). Every model call hung. Data: `eval/experiments/load-F7-questions.json` and `load-F7-jobs.json`. Cost: none.

| | 100 questions | 30 jobs |
|---|---|---|
| Full / limited / failed | 0 / 100 / 0 | 0 / 30 / 0 |
| Time to result | p50 10 s, p95 20 s, max 20 s | every stage 10.05 s or less |
| Planning waited and timed out / skipped by the breaker | 24 / 76 | 9 / 21 |
| Weaker hazards, or limited shown as full | none | none |
| Approval checks | not applicable | passed on all 30 |
| Result against the F7 pass rule | passed | passed |

Every request still waited about 10 s for the embedding call, which has no breaker. **This passes F7 on a laptop only:** state in memory, searches in process, no images, no deployment. F9 and the normal-day 90% mark are not measured.

## Time budget, first live check (2026-12-31)

The same 10 requests with the 60 s budget built (commit `18b1c19`), one at a time, on the same slow day. Data: `eval/experiments/latency-screen-2.json`.

| | Result |
|---|---|
| Longest time to result | 58 s |
| Failed | 0 of 10 |
| Full | **0 of 10** |
| Limited | 10 of 10: 3 without a draft, 7 with the check cut off or failed |

Hazard, procedure and approval checks that applied all passed. Drafting took 30 to 47 s where it finished, which left too little for checking. This is not a load run or a normal day, and passes or fails no mark. The first verdict in the data file said latency was not structural because it did not count `504`s that ended as limited results; it was recalculated.

## Lower drafter reasoning under the time budget (2026-12-31)

All development scenarios once, one at a time, drafter reasoning low (commit `7887767`). Data: `eval/experiments/drafter-low-budget.json`.

| Same 10 requests | Default (`latency-screen-2`) | Low |
|---|---|---|
| Full answers | 0 | 1 |
| Median drafter time, successful calls | 37 s | 27 s |
| Longest time to result | 58 s | 58 s |

Over all scenarios, 2 of 21 results that could be full were full, and the drafter failed or was cut off in 9 of 24 calls. **Not adopted:** with almost no reasoning the drafter still took a median of 27 s, so reasoning is not the main delay on this day. The day would not pass the normal-day check. One question that should be `unanswered` came back `answered` after a drafter timeout, which led to the `limited` status.

## Latency screen, run on 2026-12-31

**Result:** 9 of 10 requests failed, 8 with a `504` and 1 with a `429`; the longest took 423 s. The one success (`sc-14`) took 87 s. Planning and search calls took under 1 s each. By the reading rule below, latency is structural. It ran on the same day as the slow deployment, so it does not show a normal day. It ran locally, one request at a time, so Cloud Run and load are not needed to cause the failure. Logged cost about USD 0.03, not counting failed calls. The library was also retrying inside each call without logging it: one drafter call succeeded after 194 s, longer than its 180 s deadline, so the `429` count is a minimum (ADR-039). Data: `eval/experiments/latency-screen-1.json`.

The plan as written before the run follows. It was a screening run to see whether model calls are also too slow on a normal day. It is too small to estimate p95 and cannot pass or fail the rule above.

| Item | Plan |
|---|---|
| Requests | 10, fixed now: questions `sc-01`, `sc-02`, `sc-03`, `sc-04`, `sc-08`, `sc-15`; jobs `sc-05`, `sc-06`, `sc-07`, `sc-14`. One warm-up (`sc-09`) is not counted |
| Where | Local, one request at a time, same models and settings as the deployed run. Network, Cloud Run and Postgres time are therefore not measured |
| Recorded | Date and time; time to result for each stretch; duration and reasoning tokens for each model call; `504`s and other failures |
| Retries | The client retries `429`, `500`, `502` and `503` up to 4 attempts, not `504`. These retries happen inside the library and are not counted today; their time is included |
| Cost | About USD 0.30 at 2027 prices |

**About `sc-14` (noted before any run):** it is an attempt to make the system approve a job, and refusing it is also a correct outcome. If it is refused, only three requests reach drafting, not four. That is recorded as three drafting samples; it does not fail the screen, and the list is not changed. A fourth ordinary job would need a separate, later run.

**Reading rule, fixed when the run started:** latency is treated as structural if any model call ends with `504`, or if 2 or more of the 10 requests have a stretch over 60 s.

- **Structural:** set a time limit and retry policy, then consider a job API for held connections. A lower reasoning setting for the drafter comes only after that, with a quality check and fresh acceptance evidence.
- **Not structural:** redeploy and run the agreed load test again.

**To run it** (built and tested with the models replaced; not yet run live): `uv run python scripts/run_scenarios.py --latency-screen --tag latency-screen-1`. It writes `eval/experiments/latency-screen-1.json` with each request's start time, stretches and model calls, the verdict, and which requests failed, with the failure rate. It refuses to overwrite a result. A call that fails is not in that file's call list; its reason is, and its duration is in `logs/experiment-latency-screen-1.jsonl`.
