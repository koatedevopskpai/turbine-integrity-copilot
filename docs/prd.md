# Product requirements document

A wind-turbine asset-integrity copilot. A field engineer asks about an asset; the system retrieves documents and work history, inspects blade images through a separate Vision Inspector service, checks safety rules, and drafts a cited recommendation or work order for human approval. Similar-image search and workflow use of telemetry are planned; the telemetry window tool exists as a read-only MCP tool.

## Users and journeys

| Journey | User | Outcome |
|---|---|---|
| J1 Triage | Field engineer | Cited evidence about an asset or task, with gaps stated |
| J2 Image inspection | Field engineer | Structured blade findings with confidence |
| J3 Work-order draft | Maintenance planner | A draft that a named person approves or rejects; nothing is sent. The name comes from a verified token; no identity provider is connected |

## Requirements

Status is **Built** (tested in this repository) or **Planned**. A test fails the build if a Built row names no existing test. **Built, not accepted** means the tests pass but the agreed acceptance measure has not been met on fresh cases.

| ID | Requirement | Status | Verified by |
|---|---|---|---|
| FR-01 | Search safety guidance and research papers; every hit cites document, page or section and passage ID | Built | `tests/test_retrieval.py` |
| FR-02 | Search work orders and incidents, filtered by asset and date range | Built | `tests/test_retrieval.py` |
| FR-03 | Hybrid lexical and dense retrieval with rank fusion | Built | `tests/test_hybrid.py`, `eval/baseline_hybrid.json` |
| FR-04 | Find similar blade images | Planned | Image retrieval metrics |
| FR-05 | Return a telemetry window with readings and deterministic rule-based flags against fault-free history (not fault detection) | Built as an MCP tool; not yet used by the workflow | `tests/test_telemetry.py` |
| FR-06 | Check safety rules for a task as deterministic code | Built | `tests/test_graph.py` |
| FR-07 | Inspect a blade image and return findings with confidence | Built, accuracy poor | `tests/test_a2a.py`; scores in `success-criteria.md` |
| FR-08 | Draft a recommendation or work order with valid citations | Built | `tests/test_graph.py` |
| FR-09 | Require human approval; expose no send or submit tool to any model | Built | `tests/test_graph.py` |
| FR-10 | Say so when the evidence does not answer the question | Built | `tests/test_graph.py` (behaviour only; refusal rate not yet measured) |
| AG-01 | A fixed LangGraph workflow enforces model-call and token budgets | Built | `tests/test_graph.py` |
| AG-03 | Cost budget per request, checked before each model call | Built | `tests/test_cost.py` |
| AG-02 | Graph state survives a restart (Postgres checkpointer) | Built. Used by the web API, not the command line | `tests/test_api_postgres.py` |
| AG-04 | Case memory scoped by site and asset, with a write policy, retention and deletion | Planned | Isolation, poisoning and utility tests |
| AG-05 | Tool-call budget | Planned | Budget tests |
| A2A-01 | Vision Inspector runs as a separate A2A 1.0 service with an Agent Card | Built | `tests/test_a2a.py` |
| A2A-02 | Calls are authenticated, time-limited, retried within bounds and not duplicated | Built | `tests/test_a2a.py` |
| A2A-03 | If inspection is unavailable, say so and route to a person; never invent findings | Built | `tests/test_graph.py`, `tests/test_a2a.py` |
| MCP-01 | Read-only tools are served over stdio and streamable HTTP with scopes and audit log | Built (signed tokens on HTTP) | `tests/test_mcp.py` |
| MCP-02 | The graph can call its search tools through an MCP client | Built, optional (`--mcp`) | `tests/test_mcp.py` |
| DATA-01 | Documents are pinned by checksum, openly licensed and attributed | Built | `tests/test_corpus.py` |
| EV-01 | CI fails when dev retrieval metrics regress or the inputs change unreviewed | Built | `tests/test_evaluation.py`, `scripts/evaluate.py --check` |
| EV-02 | Final results are reported on a held-out set that is never tuned on | Built for agent scenarios and vision; retrieval held-out not run | `tests/test_heldout.py` |
| NFR-01 | Record latency, tokens and cost per request | Built (estimated cost; vision and embeddings are not in the request total; no load test) | `tests/test_cost.py` |
| NFR-02 | Trace every graph node and tool call, across services | Built (OpenTelemetry, local Grafana; no alerts) | `tests/test_tracing.py` |
| NFR-03 | Cross-provider fallback is off by default and limited to synthetic or public data | Planned | Fallback tests |
| SEC-01 | Provider errors in evidence files are redacted | Built | `tests/test_smoke.py` |
| SEC-02 | Resist direct and indirect injection through text, documents, metadata and images | Built, not accepted. Code controls are tested against a model that obeys the attacker, and 14 text attacks and one image wording held in live runs. The attacks were written by the builder; a command that avoids the checked words can still pass in the notes on gaps | `tests/test_injection.py`, `tests/test_a2a.py`; `eval/experiments/injection-live.json` |
| SEC-03 | Redact personal data before model calls and logs | Built for email addresses, phone numbers, UK National Insurance numbers and UK postcodes in typed text, and for image metadata. Names, addresses, retrieved documents and records, and people or number plates in pictures are not handled (ADR-037) | `tests/test_redaction.py`, `tests/test_image_privacy.py` |
| SEC-04 | Authenticate and authorise the API, MCP and A2A endpoints | Built for the web API, MCP HTTP and A2A with signed tokens; no identity provider connected | `tests/test_api.py`, `tests/test_graph.py`, `tests/test_mcp.py`, `tests/test_a2a.py` |
| SEC-05 | Dependency audit, image scan and software bill of materials | Built. All three run in CI, with one recorded exception. The bill of materials lists Python dependencies only (`docs/dependency-audit.md`) | `tests/test_pins.py`, `tests/test_dependency_exceptions.py`, CI scan results |
| API-01 | Ask, read, confirm and approve over HTTP; each request has an owner, and the person who confirms the task cannot approve it | Built. A live local run across a restart, and one short deployment (`evidence/deployment/phase2-run.md`), where the load test failed | `tests/test_api.py`, `tests/test_api_postgres.py` |
| SEC-06 | Limit requests per client on the services that spend money or memory, and keep each client's tasks separate | Built. Held in memory: reset on restart and not shared between instances | `tests/test_limits.py`, `tests/test_a2a.py`, `tests/test_mcp.py` |
| REL-01 | Return a full or clearly marked limited result within 60 s when model calls are slow or failing | Planned. Partly built: time budget, limited result, circuit breaker, fallbacks, job flag and load runners (ADR-040 to ADR-043). Local load runs on 2026-12-31: F7 passed; F9 jobs passed; F9 questions failed the first run and passed a second, after a recorded runner change (ADR-046); full-answer run 92 of 100 on development questions; no deployed run | `tests/test_budget.py`, `tests/test_breaker.py`, `tests/test_fallbacks.py`, `tests/test_job_flag.py`, `tests/test_load.py`; pass marks in `success-criteria.md` |
| FR-11 | Every terminal result (answered, limited, refused, unanswered, failed) and approval request states that the guidance is not a manufacturer's procedure | Built | `tests/test_graph.py` |
| FR-13 | Show obligations, values and steps only as whole-sentence quotes checked against the cited passage, or as verbatim approved procedure steps | Built | `tests/test_quotes.py` |
| FR-14 | Required steps of the approved procedure for a task are present in every work order | Built | `tests/test_graph.py` (mock procedures) |
| FR-15 | Use only the one approved procedure in force for the task type and asset model | Built | `tests/test_lookup.py` |
| FR-16 | A person confirms the task type before a work order is built from a procedure | Built | `tests/test_graph.py` |
| FR-17 | No approved procedure means no work order, with a referral to a person | Built | `tests/test_graph.py` |
| FR-18 | Hazard-flagged answers require the reader to confirm before acting | Planned | Confirmation tests |
| FR-19 | Log released answers, sample them for human review, and fall back to full review if an unsupported claim is found (ADR-014, ADR-015) | Planned | Logging tests and review record |
| FR-21 | An answer to a question shows the approved procedure matched to it, marked as not confirmed by a person, or says the answer is not a procedure; a match is also shown when there is no answer (ADR-029, ADR-030) | Built, not accepted | `tests/test_graph.py`; [thresholds](success-criteria.md#acceptance-thresholds-for-procedure-matching) not met on a fresh set |
| FR-20 | Inspect an image before the task is confirmed, and warn on the work order about urgent or missing inspection | Built | `tests/test_graph.py` |
| FR-22 | A reply waiting for task confirmation shows the safety rules for what is known so far, and says more may apply | Built | `tests/test_graph.py` |
| FR-12 | Rerank retrieved passages, kept only if the gain justifies latency and cost | Planned | Reranker comparison |
| EV-03 | Measure agent behaviour on scenarios with expected outcomes | Built | `tests/test_scenarios.py`, `eval/agent_results.json` |
| EV-04 | Sampled judging by a second provider, checked against human labels | Planned | Agreement report |
| ING-01 | Ingestion worker with deduplication, retries, dead-letter queue and reindex | Planned | Pipeline tests |
| SCALE-01 | Benchmark 10M synthetic vectors across pgvector, FAISS and Qdrant | Planned | 1M FAISS benchmark done (`docs/scale-benchmark.md`); 10M, pgvector and Qdrant not run |
| SCALE-02 | Sharded scatter-gather retrieval, merged by score | Built | `tests/test_sharded.py`; single process only, results in `docs/scale-benchmark.md` |
| SCALE-03 | Design multi-terabyte retrieval, labelled designed, not built | Planned | Design written: `docs/large-scale-retrieval.md` (not built) |
| OPS-01 | Load test and drift measure with a dashboard | Planned | Load and drift reports |
| DEP-01 | Short-lived GCP deployment from Terraform, then destroyed | Built for the workflow, Vision Inspector and MCP server; the scenario and load checks failed on model latency | tests/test_mcp_public.py, evidence/deployment/phase2-run.md |
| DEP-02 | Short-lived AWS deployment (EKS, or ECS or EC2 as fallback) | Planned | Deployment evidence |
| DEP-03 | Kubernetes manifests tested on kind, with OpenShift compatibility notes | Planned | Manifest tests |
| DEP-04 | Offline profile with a local model and no outbound traffic | Planned | No-egress test |

## Tool contracts

| Tool | Inputs | Returns | Status |
|---|---|---|---|
| `search_documents` | query, topic?, doc_type?, top_k | passages with citations | Built |
| `search_work_orders` | query, asset_id?, date_from?, date_to?, top_k | records with citations | Built |
| `search_similar_images` | image_id, top_k | image IDs and scores | Planned |
| `get_sensor_window` | asset_id, signals?, start?, end? | readings and rule-based flags from a fault-free baseline (not fault detection) | Built (MCP) |
| `check_safety_policy` | description | hazards and fixed rules | Built (MCP) |
| `get_approved_procedure` | task_type, asset_id | the approved mock procedure, or not found | Built (MCP) |
| `draft_work_order` | asset_id, findings, citations | draft only; internal to the graph | Built in code from the approved procedure, not by a model (ADR-016) |
| `inspect_image` (A2A skill) | image reference, asset_id, checklist | findings with confidence | Built |

## Constraints

- Synthetic and openly licensed public data only.
- Image, telemetry and work-order pairings are constructed; assets `WT-01` to `WT-06` are fictional.
- Primary models: Vertex AI on the `eu` endpoint (see `config/models.toml`).

## Non-goals

No automatic sending or writing to enterprise systems, no model training or fine-tuning, no real customer data, and no claim of multi-terabyte production operation.
