# Product requirements document (draft)

> Draft skeleton for Day 1; requirements and contracts to be completed in Days 2–4. Every requirement will get an ID linked to a test or evaluation metric.

## Product summary

A wind-turbine asset-integrity copilot. A field engineer asks about an asset; the system retrieves relevant documents, history and similar inspection images, inspects blade images through an A2A Vision Inspector, checks telemetry and safety rules deterministically, and drafts a cited recommendation or work order for human approval.

## Users and journeys

1. **Triage:** engineer asks about a turbine; assistant returns cited evidence and gaps.
2. **Image inspection:** engineer attaches an inspection image; Vision Inspector returns structured findings with confidence.
3. **Work-order draft:** assistant drafts a work order; a human must review/approve; no automatic send or submit.

## Requirements (to be filled with IDs)

- Functional: retrieval, citations, telemetry lookup, safety policy checks, vision inspection, draft work order, human approval gate.
- Agent/orchestration: LangGraph supervisor/specialists, bounded state, budgets, Postgres checkpointer.
- A2A: separate Vision Inspector service; Agent Card, auth, task lifecycle, artifact schema, timeouts/retries/idempotency and contract tests.
- MCP: read-only FastMCP tools over stdio and streamable HTTP; auth/scopes, allowlist, audit log, client binding and tests.
- Data: WTBD images, CARE to Compare v6 subset, pinned public documents and synthetic work orders/incidents.
- Evaluation: fixed safety gates and baseline-first quality gates on dev/held-out splits.
- Security: OWASP LLM Top 10 mapping, input/output guardrails, no secret exposure, human approval.

## Non-goals

- No automatic send/submit tool or autonomous write action.
- No real customer data.
- No claim of multi-TB production operation; the scale work is a synthetic 10M-vector benchmark plus a written multi-TB design.

## Open decisions

See `decisions.md`. Reranker, case memory, multi-provider judging and live EKS are planned in later releases; details are in the external build plan.
