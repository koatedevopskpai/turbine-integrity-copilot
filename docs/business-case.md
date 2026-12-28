# Business case (draft)

> Draft skeleton for Day 1; to be completed in Days 2–4. This is an illustrative portfolio project using synthetic and openly licensed public data — not a real client engagement.

## Problem

Wind-farm operations teams must combine inspection images, asset history, O&M documentation and telemetry under time pressure, while keeping safety decisions and work-order approvals with qualified people.

## Intended users

- Field engineers and maintenance planners
- Asset-integrity / reliability engineers
- Operations and compliance reviewers

## Value hypothesis

- Faster, evidence-backed asset assessments with citations and image findings.
- Safer recommendations through deterministic safety checks and human approval.
- Measurable quality and cost through an evaluation gate and per-request tracing.

All value figures in this project are stated assumptions, not measured customer outcomes.

## Out of scope

- Automatic dispatch, sending or writing to enterprise work-order systems.
- Real customer data or production operations claims.
- Model fine-tuning or training a vision-language model.

## Risks and mitigations

- Hallucinated or unsupported findings → citations, claim checks, low-confidence human review.
- Image/telemetry pairings are constructed → state clearly in data card and README.
- Public-data licence obligations → pin licences and attribution in `data-licences.md`.
- Cloud and provider cost/availability → budgets, quotas and opt-in fallback.
