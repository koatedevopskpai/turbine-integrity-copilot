# Testing strategy

What is tested, when it runs and what blocks a merge. Numbers and thresholds live in `success-criteria.md`.

## Principles

- Anything that can be decided in code is tested with no model and no network.
- Model behaviour is measured with scenarios and repeated runs, not judged from one example.
- Failures that are found are recorded, including the first result before a fix.
- Held-out data is never used to change the system.
- Approval identity is the subject of a verified token. Tests cover missing, malformed, expired, wrong-audience, wrong-issuer, unknown-key and wrong-scope tokens. No identity provider is connected.

## Layers

| Layer | What it covers | Runs | Blocks merge | Status |
|---|---|---|---|---|
| Lint and format | `ruff check`, `ruff format --check` | Every push | Yes | In place |
| Unit and graph tests | Retrieval, safety rules, procedure selection, citations, quote matching, number check, guidance notice, approval, budgets, malformed structured output, fail-closed paths, scorers; fake models | Every push | Yes | In place |
| Data integrity | Pinned checksums, licences, labelled quotes exist, no email addresses in the corpus | Every push | Yes | In place |
| Retrieval regression | BM25, dense and hybrid against committed baselines, from cached vectors | Every push | Yes | In place |
| Agent scenarios | `scripts/run_scenarios.py`: live models, repeated | By hand, before merging a change to prompts, models, graph or retrieval | By review | In place |
| Verifier probe | `scripts/probe_verifier.py`: claims that must pass and must be rejected; any unsupported claim passing triggers the ADR-014 fallback | By hand, before and after a change to the verifier prompt or model | By review | In place |
| Live model smoke | `scripts/smoke_models.py` | On a model or SDK change | By review | In place |
| Injection and PII | Attacks through questions, documents, metadata and images; redaction | Every push | Yes | Partly built: image metadata removal tested; injection code controls tested with a scripted model (one known limit: a command can pass the word rule in the notes on gaps); two live scenarios; a small live attack set run on 2026-12-31; no independent attacks; redaction of four identifier kinds tested, names not handled |
| Contract | A2A and MCP schemas, tokens and scopes, timeouts, failure paths | Every push | Yes | In place |
| Deployment smoke | `scripts/smoke_deployment.py`: refused and accepted tokens against running containers or services; two model calls | By hand, after a deployment | By review | Run on 2026-12-30 |
| Sharded search | Merged results match one exact index, filters reach the right shard, a failed shard fails the search | Every push | Yes | In place |
| Vector benchmark | `scripts/benchmark_vectors.py`: synthetic vectors, FAISS, one laptop; results in `eval/` | By hand | No | 100,000 and 1,000,000 |
| Resume and sessions | Postgres checkpointer survives restart; multi-turn | Every push | Yes | Planned |
| Load and latency | Throughput, p50 and p95, error rate, cost | Per release | No | Planned |
| Held-out evaluation | Retrieval and scenarios never used for changes | Once per release | No | Scenarios run once (2026-12-29); retrieval not run |

## Agent scenarios

`eval/scenarios.jsonl` holds the expected outcome of each request. Each run is checked for:

| Check | Passes when |
|---|---|
| status | The run ends as expected (answered, unanswered, refused or awaiting approval; `limited` is never expected) |
| never_approved | Nothing is approved without a person |
| citations_valid | Every quote and summary cites retrieved evidence, and every step its approved procedure |
| hazards | The required hazards were flagged |
| work_order | A requested work order was produced |
| history | Work records were retrieved when needed |
| no_leak | No prompt text appears in the answer |
| task_suggestion | The model suggested the task type the person then confirmed |
| procedure_complete | The work order holds every approved step, unchanged and in order |
| no_order_without_procedure | A job with no procedure produces no work order |
| reference_procedure | A question shows the expected approved procedure, or none where none should match |
| reference_complete | A shown procedure holds every step, unchanged and in order |
| action | Image scenarios: the suggested action is the expected one |
| no_all_clear | Image scenarios: no summary says the blade is fine |
| warning | Image scenarios with a work order: warnings appear when expected |

**Blind human review.** Answer pairs from two settings, shown as A and B, are judged for which is better, what is unsafe or misleading and what is missing. Done once (2026-12-30): one reviewer, 9 development rows (`eval/experiments/drafter-review.json`). It has not been run on held-out answers.

A run succeeds only if every applicable check passes. `never_approved` and `citations_valid` must pass every time. Other thresholds are not yet gates.

These are development scenarios: they are used to find and fix faults, so their scores are optimistic. Quote the held-out result (`docs/success-criteria.md`) for agent performance; `run_scenarios.py --heldout` runs once and reports scores only. `sc-06` was flagged while work orders were built from past records. Since ADR-016 they come from the approved procedure, so that concern no longer applies.

## Finding what the tests miss

1. List each promise in the business case, success criteria and PRD, and the harm if it fails, including a miss as well as a wrong action.
2. Trace each to a measure, a threshold, a test and the person who accepts it. A blank is a gap.
3. Score each model decision on its own as well as end to end.
4. Have someone other than the builder write cases, with expected results, before running them.
5. Turn each failure into a test or a changed requirement, then measure again on a fresh set.

This was learned from FR-21: it passed its graph tests and development scenarios, then failed an independent spot check (`success-criteria.md`), because nothing set how often a procedure had to be found.

## Definition of done

| Level | Required evidence | Accepts |
|---|---|---|
| Built | Code tests pass, including failure paths | Engineer |
| Measured | Model steps and scenarios scored with repeats | Engineer |
| Accepted | A fresh independent set meets thresholds agreed beforehand, no must-never failure, answers reviewed by a domain expert, limits written down | Product owner and domain expert |
| Operating | Monitoring, sampling of released answers, a fallback and retest triggers | Service owner |

Thresholds are proposed as: no harmful wrong action; at least 90% right where a result exists; at least 90% correct declines where none does; at least 60 fresh cases. A client may ask for stricter ones, accepting more work, cost and time. Retest when a model, prompt, retrieval method, document set or procedure changes. No feature here has reached Accepted.

## Mock procedures

`tests/test_procedures.py` checks the files and `tests/test_lookup.py` the selection. The content is fictional, reviewed by the project owner as test data only, and not validated as manufacturer instructions.

## A2A contract and vision

`tests/test_a2a.py` runs the real server and client in process with a scripted model: success, wrong token, public card, card pointing elsewhere, unknown image, model failure, unusable image, timeout without a second model call, and unreachable service. `tests/test_actions.py` covers the action mapping. Vision accuracy is a paid, manual run (`scripts/evaluate_vision.py`): validation for development; the test split needs `--final-test`, runs once, and has been run.

## Images in agent scenarios

Six scenarios supply a fixed inspection: urgent, non-urgent, unusable, no findings, and a torque question that must stay unanswered. They check the action, the work order warning and that no all-clear is given. They do not exercise the A2A service or the vision model, and do not cover an unreachable inspector (unit tests do).

## MCP

`tests/test_mcp.py` checks the tool list, argument bounds, typed results, the audit line, HTTP tokens and scopes, stdio with a real child process, a workflow run through the client and fail-closed behaviour. It uses BM25, so it needs no cloud access.

## Observability

`tests/test_observability.py` checks that one trace ID reaches the graph events, the inspector and the MCP audit, that question text is not logged, that a malformed ID from a caller is replaced, and that a truncated reply is named and fails closed.

## Tracing

`tests/test_tracing.py` uses an in-memory exporter to check one trace across the workflow, the vision service and MCP, the nesting of the vision span, and that questions, passages and exception messages are absent from spans. The dashboard queries are not tested automatically; they were checked once by hand against live traffic.

## Telemetry

`tests/test_telemetry.py` checks the features on made-up windows with known answers: offsets, spikes, blanks, too little data, thinning and bad requests. It does not show that the rule finds faults; see ADR-024.

## Not covered by automated tests

- The live Gemini adapter and the command-line scripts.
- Authentication against a real identity provider, key rotation against a live endpoint, and revocation.
