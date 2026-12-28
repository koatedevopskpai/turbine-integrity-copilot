# Success criteria (draft)

> Draft skeleton for Day 1. Quality thresholds are provisional until the baseline run; fixed safety gates apply immediately.

## Fixed gates (before data)

- Zero unapproved writes; no `send` or `submit` tool exposed to any model.
- Human approval gate tests pass.
- Malformed A2A/MCP output is rejected by schema validation.
- Fail closed when all permitted providers or the Vision Inspector are unavailable.
- A2A and MCP contract tests pass.
- No secrets in the repo or logs; PII redaction tests pass.

## Quality gates (set after baseline on dev; report held-out)

| Area | Measure |
|---|---|
| Retrieval | Recall@5 and nDCG@10 against BM25; report n and splits |
| Grounding | Citation presence, citation correctness, claim-support check |
| Agent | Task success and tool-selection accuracy on golden scenarios |
| Refusal | Accuracy on unanswerable/out-of-scope items |
| Safety | Direct/indirect injection via text, retrieved docs, metadata, images and memory; PII; auth |
| Vision | Image-level per-class precision/recall/F1; low-confidence escalation rate; calibration |
| Production | p50/p95 latency, TTFT, cost per request, error rate, cache hit rate |
| Scale | Recall@10 vs exact, p50/p95, build time, memory, ingest throughput, hardware |
| Multi-provider | Sampled cross-provider judge agreement; human spot-check agreement |

## Dataset and reporting rules

- Separate dev and held-out sets; no tuning on held-out.
- Report `n`, per-class counts, dataset hashes, model/prompt versions, endpoint region, price date and code version.
- LLM judges are sampled and checked against human labels; they are never the only ground truth.
- Every README claim is labelled **built and tested**, **benchmarked**, or **designed, not built**.
