# Success criteria

## Fixed gates

- No unapproved write; no send or submit tool exposed to any model.
- Approval-gate, A2A and MCP contract tests pass.
- Fail closed when no permitted provider or the Vision Inspector is available.
- No secrets in the repository or logs.

## Retrieval results (2026-12-29, dev split)

54 answerable queries, 3 unanswerable not scored. Sources: `eval/baseline_*.json`. 567 document passages, 40 work orders and incidents.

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
