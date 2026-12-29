# Success criteria

## Fixed gates

| Gate | Status |
|---|---|
| No unapproved write; no send or submit tool exposed to any model | Tested |
| Every terminal result (answered, refused, unanswered, failed) and approval request carries the guidance notice | Tested |
| Every quote and summary cites retrieved evidence; every work order step cites its approved procedure | Tested |
| Obligations, values and steps appear only as quotes found word for word in the cited passage, or as verbatim approved procedure steps | Tested |
| A person confirms the task type before any work order | Tested; typed name only |
| Only one approved procedure in force per task type and asset model | Tested |
| No approved procedure means no work order | Tested (mock procedures) |
| A work order holds every required step, in order and unchanged, with its hold-point flag | Tested (mock procedures); hold points are not enforced |
| Malformed structured model output is rejected or fails closed without a draft | Tested |
| Model errors and exhausted budgets end without a draft | Tested |
| Identity of the person confirming a task or approving a work order | Typed name only; not authenticated until SEC-04 is built |
| Fail closed when no permitted provider or the Vision Inspector is available | Not yet built |
| A2A and MCP contract tests pass; malformed outputs are rejected | Not yet built |
| PII is redacted before model calls and logs | Not yet built |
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
- The second fix was made after seeing these scenarios, so the later score is optimistic. There are no held-out scenarios yet.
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

## Blade inspection (2026-12-29, WTBD validation split, `gemini-3.8-flash`)

159 images, first prompt, no tuning. Source: `eval/vision_results.json`. The test split has not been run.

| Class | Precision | Recall | F1 | Second annotator F1 |
|---|---|---|---|---|
| surface_injure | 0.43 | 0.73 | 0.55 | 0.93 |
| corrosion | 0.40 | 0.78 | 0.53 | 0.82 |
| thunderstrike | 0.50 | 0.67 | 0.57 | 1.00 |
| crack | 0.12 | 0.26 | 0.17 | 0.95 |
| craze | 0.33 | 0.03 | 0.06 | 0.95 |
| hide_craze | 1.00 | 0.03 | 0.06 | 0.97 |
| **Macro** | | | **0.32** | **0.94** |

- **Not usable for decisions.** 30 of 159 images were reported unusable.
- `craze` and `hide_craze` are mostly reported as `crack` or `surface_injure`.
- `crack` includes whole turbines with broken blades. The prompt describes a crack on a blade surface, so these are often missed. The class descriptions in the prompt are our guesses; the dataset gives names only.
- Every image has a defect, so false alarms on healthy blades cannot be measured.
- The reported confidence has not been calibrated, so the low-confidence flag means little.
- Any prompt tuning must use the training split, then be measured here.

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
| Security | Injection, PII and authorisation tests; OWASP LLM Top 10 mapping |

Thresholds for these are set after their first baseline.
