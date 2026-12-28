# Success criteria

## Fixed gates

- No unapproved write; no send or submit tool exposed to any model.
- Approval-gate, A2A and MCP contract tests pass.
- Fail closed when no permitted provider or the Vision Inspector is available.
- No secrets in the repository or logs.

## Retrieval: BM25 baseline (2026-12-28)

Dev split, 32 answerable queries. Source: `eval/baseline_bm25.json`.

| Collection | n | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| Documents (489 passages) | 26 | 0.54 | 0.81 | 0.41 | 0.50 |
| Work orders and incidents (40) | 6 | 1.00 | 1.00 | 0.81 | 0.87 |
| Overall | 32 | 0.63 | 0.84 | 0.48 | 0.57 |

**Read these with care:**

- The queries and relevance labels were drafted by an AI model and **have not been reviewed by a person**.
- Relevance means containing the labelled phrase. Another passage may also answer the question and is counted as a miss, so scores may be understated.
- Six work-order queries over 40 records is too small to support a conclusion.
- One query changes overall Recall@5 by about 0.03.
- The queries were written to sound like an engineer, after reading samples of the corpus.

The held-out split (17 answerable, 2 unanswerable) has not been run.

## Targets for hybrid retrieval (provisional)

On dev documents: Recall@5 at least 0.75 and nDCG@10 at least 0.65, with work-order scores not falling. Confirm after the labels are reviewed.

## Later measures

| Area | Measure |
|---|---|
| Grounding | Citation presence and correctness, claim support |
| Agent | Task success and tool-selection accuracy |
| Refusal | Accuracy on unanswerable queries |
| Vision | Per-class precision, recall and F1; escalation rate |
| Production | p50 and p95 latency, time to first token, cost per request, error rate |
| Security | Injection, PII and authorisation tests; OWASP LLM Top 10 mapping |

Thresholds for these are set after their first baseline.
