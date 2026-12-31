# Threat model

Draft of 2026-12-31, written by Claude, which built the system, from the code and the recorded tests. No security specialist has reviewed it, and no penetration test has been run.

Mapped to the [OWASP Top 10 for LLM Applications 2026](https://github.com/GenAI-Security-Project/GenAI-LLM-Top10), published August 2026.

## What is being protected

| Asset | Harm if it fails |
|---|---|
| Work orders and their steps | Someone follows a wrong or missing safety step |
| Approval and task confirmation | Work goes ahead that no authorised person agreed to |
| Questions, work records and images | Personal or site information reaches someone who should not have it |
| Cloud account and model budget | Unplanned cost, or use of the account by others |

## Trust boundaries

| Boundary | What crosses it | Who is trusted |
|---|---|---|
| User to workflow | Question, asset ID, image ID | Nobody: all input is untrusted |
| Retrieved text to models | Guidance, papers, work records | Treated as data. Records are written by people and could be hostile |
| Workflow to Vertex AI (`eu`) | Questions, passages, images | Google, under the project's terms |
| Workflow to Vision Inspector (A2A) and MCP server | Requests with a signed token; replies | Replies are checked against a fixed schema |
| Person to approval | Signed token | The issuer. Today that is a development signer, not a real identity |
| Build to run | Dependencies, base images, datasets, documents | Partly pinned (LLM04) |

Today the workflow runs from a command line on one machine. The workflow API, Vision Inspector and MCP server have run on Cloud Run for one short, destroyed deployment. The web API also runs locally, with its state in Postgres. There is no user interface.

## OWASP mapping

Status: **Controlled** means a control exists and is tested for the cases listed. **Partly** means known gaps remain. **Open** means little or nothing is done. No status means "secure".

| Risk | Status | What is in place | What is missing |
|---|---|---|---|
| LLM01 Prompt Injection | Partly | Untrusted text escaped and marked as data; fixed workflow; code controls tested against a model that obeys the attacker (`tests/test_injection.py`); 14 simple text attacks and one image wording held live (`eval/experiments/injection-live.json`) | Attacks written by someone other than the builder; varied image attacks. A planted sentence in a record can be quoted, labelled as a record. A command avoiding the checked words can pass in the notes on gaps |
| LLM02 Sensitive Information Disclosure | Partly | Email addresses, phone numbers, National Insurance numbers and postcodes are removed from typed questions and tool searches before storage and Vertex; logs and traces hold no questions or passages; image metadata removed; `.env`, keys and logs ignored by git | Names and addresses are not redacted, nor are retrieved records; faces and number plates untouched; no retention rule or data protection assessment; any `records:read` token can read every asset's records |
| LLM03 Excessive Agency | Partly | No send or submit step; MCP tools are read-only; steps come from the approved procedure in code; approval needs a signed scope (`tests/test_graph.py`, `tests/test_mcp.py`); through the web API the confirmer cannot approve and the record is stored (`tests/test_api.py`) | From the command line one person can still do both; the stored record can be changed by anyone with database access; hold points are shown, not enforced |
| LLM04 Supply Chain | Partly | Locked dependencies with a weekly audit and bill of materials; application images scanned weekly; images, CI actions, `uv` and telemetry files pinned (`tests/test_pins.py`); corpus documents pinned by SHA-256; blade dataset checked against its publisher's MD5 | High and critical flaws with no fix remain in the base image; the dashboard image is not scanned; the bill of materials omits operating system packages; no branch protection on the current plan for a private repository |
| LLM05 Data and Model Poisoning | Partly | Fixed, pinned documents; synthetic records in git; no training or fine-tuning; retrieval scores checked in CI | No review or signing of new work records; committed embeddings are not verified against the model; a hosted model can change behind its name |
| LLM06 Unbounded Consumption | Partly | Per request: model call, token and USD 0.25 cost limits; output limits; image size limits (`tests/test_cost.py`). Per client: inspection and tool call limits, a daily total for inspections, and a bounded task store (`tests/test_limits.py`, `tests/test_a2a.py`, `tests/test_mcp.py`) | Limits are held in memory, per instance, and reset on restart. No limit on request body size or on refused requests. No alert on spend outside the deployment budget |
| LLM07 Misinformation | Partly | Safety text quoted from its source; summaries checked and labelled unverified; gaps stated; approval needed for work | Claim support not reviewed by a person at scale; procedure matching missed its threshold; blade inspection is not fit for decisions and its confidence is not calibrated |
| LLM08 Hidden Context Exposure | Controlled for the cases tried | Prompts hold no secrets or credentials; no prompt text appeared in 42 live attack runs; the security controls do not depend on a prompt staying secret | A wider set of extraction attempts |
| LLM09 Vector and Embedding Weaknesses | Partly | One curated document collection; work records filtered by asset in search | No per-user access control on retrieval; asset filtering is a convenience, not a permission; poisoned or crafted records are not detected |
| LLM10 Improper Output Handling | Partly | Model replies must match a schema; unsupported text is not returned; output goes to a terminal as JSON, which escapes control characters; nothing executes model output | Any web interface must escape all model and record text; not yet built or tested |

## Threats outside the list

| Threat | Today | Missing |
|---|---|---|
| A developer's Google credential is exposed | The local Vision Inspector container mounts the developer's application default credentials, read-only | A service account limited to calling Vertex. A compromised container could otherwise act as the developer |
| A stolen or misused token | RS256, issuer, audience, expiry and scope checked (`tests/test_mcp.py`, `tests/test_a2a.py`) | No revocation or replay protection; a development signer whose key holder can be anyone |
| One client reads another's web API request | Each request has an owner; others get "not found". A person with a confirm or approve scope can read any request (`tests/test_api.py`) | No per-asset or per-team limit on who may decide |
| Question text and names kept in the database | Tokens are not stored (`tests/test_api_postgres.py`) | No retention period or deletion call |
| One client reads another's A2A task | Found on 2026-12-31 and fixed: any authenticated client could list every task. Tasks are now held per token subject (`tests/test_a2a.py`) | Nothing known |
| Traffic read or changed in transit | Local services use plain HTTP on the loopback address; Cloud Run provided TLS | TLS for any other deployment |
| Public service URLs | The application checks tokens; instances were capped at 1 | Platform access control in front of the application |
| Local dashboard | Grafana allows anonymous access, bound to the loopback address | Not for a shared host |
| The model service is slow or down | 60 s budget, own retries, circuit breakers and limited results, with no model text where drafting failed (`tests/test_budget.py`, `tests/test_fallbacks.py`) | No deployed load run; alerts notify nobody |
| Planning fails on an out-of-scope request | Passages and safety rules only; nothing drafted or written (`tests/test_fallbacks.py`) | No scope check in that state; accepted for now |
| A caller marks a question as a job | A person still chooses the task and another approves (`tests/test_job_flag.py`) | Marking is not limited to a role |

## Order of work

Ranked by likely harm against effort. Items 1, 3, 4, 5 and 6 were done on 2026-12-31.

| # | Action | Risk | Cost |
|---|---|---|---|
| 1 | Done: per-client rate limits on the Vision Inspector and MCP server, and a bounded task store | LLM06 | Code only |
| 2 | A least-privilege service account for the container in place of the developer's credential | Credential exposure | A cloud setting, to be approved |
| 3 | Done: one client cannot read another's A2A task | Access control | Code only |
| 4 | Done: scan the container images; pin base images, actions and the telemetry download | LLM04 | Free tools, downloaded |
| 5 | Done in the web API: separate confirmer and approver; a durable approval record | LLM03 | Code; storage with deployment |
| 6 | Done: structured identifiers are removed from typed text; names are not | LLM02 | Code |
| 7 | Attacks by someone other than the builder | LLM01, LLM08 | A person's time |

A real identity provider, per-user access to records and a data protection assessment need a client, and are recorded here as not done.
