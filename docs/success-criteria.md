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
| Documents (567 passages) | 26 | 0.58 | 0.85 | 0.42 | 0.52 |
| Work orders and incidents (40) | 6 | 1.00 | 1.00 | 0.81 | 0.87 |
| Overall | 32 | 0.66 | 0.88 | 0.49 | 0.58 |

**Changes to the baseline:**

- 2026-12-29, label fixes (dev-017 pointed at the wrong passage; other quotes tightened): documents nDCG@10 0.50 to 0.49, overall 0.57 to 0.56, Recall@5 unchanged.
- 2026-12-29, McMorland et al. added (489 to 567 passages), no queries added: see the table for the new figures.
- 2026-12-29, second label review (longer quotes): documents nDCG@10 0.481 to 0.479, overall 0.554 to 0.551, Recall@5 unchanged.
- 2026-12-29, third label review (alternatives for eight queries, four wider quotes): documents Recall@5 0.54 to 0.58 and nDCG@10 0.48 to 0.52. BM25 itself did not change.

**Read these with care:**

- The queries and relevance labels were drafted by an AI model. The project owner reviewed the dev questions on 2026-12-29 and the dev labels are now frozen. **Held-out labels are not yet reviewed.**
- Relevance means containing the labelled phrase or a listed alternative. Alternatives were added to eight dev queries by keyword search, so others are probably still missing. They were chosen after BM25's misses had been seen.
- Held-out queries have no alternatives yet, so held-out and dev scores are not comparable until they get the same review.
- Six work-order queries over 40 records is too small to support a conclusion.
- One query changes overall Recall@5 by about 0.03.
- The queries were written to sound like an engineer, after reading samples of the corpus.

The held-out split (20 answerable, including 3 with metadata filters, and 6 unanswerable) has not been run.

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
