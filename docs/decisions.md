# Decisions

## ADR-001: LangGraph for stateful orchestration

- **Status:** Accepted
- **Decision:** Use LangGraph for the supervisor/specialist workflow, shared state, Postgres checkpointer and human approval gate. Use LangChain only where LangGraph requires it; do not use Haystack.
- **Rationale:** The role asks for a framework while also expecting work below the framework level. Retrieval stays direct Python behind a small interface so chunking, fusion, filtering and evaluation can be measured against BM25.

## ADR-002: A2A for the Vision Inspector, MCP for read-only tools

- **Status:** Accepted
- **Decision:** The Vision Inspector is a separate A2A service (`a2a-sdk==1.4.1`, spec 1.0). MCP via FastMCP exposes read-only tools over stdio and streamable HTTP. `draft_work_order` stays internal to the graph and is not exposed via MCP.
- **Rationale:** A2A is agent-to-agent delegation; MCP is agent-to-tool access. Neither is a substitute for the other. No send/submit tool is exposed to any model.

## ADR-003: Provider strategy

- **Status:** Accepted
- **Decision:** Vertex Gemini is primary. OpenAI is available for opt-in fallback on synthetic/public data and independent judging. DeepSeek is an optional text-only judge on synthetic/public evaluation samples only; never routing, drafting, vision, fallback or customer-like data.
- **Rationale:** Demonstrates provider abstraction without silently moving data outside the EU. Cross-provider fallback is off by default.

## ADR-004: Kubernetes and AWS

- **Status:** Accepted
- **Decision:** Build and test manifests on kind before any live EKS deployment. Live EKS is short-lived and subject to AWS spend ceiling, permissions, quotas and cleanup verification; ECS/EC2 is the fallback. AWS model calls use OpenAI/Gemini Developer API keys in AWS Secrets Manager — no Bedrock, DeepSeek or Vertex ADC on AWS.
- **Rationale:** Keeps cloud spend bounded and shows the model layer does not depend on the hosting cloud.

## ADR-005: OpenShift

- **Status:** Accepted
- **Decision:** Do not install OpenShift Local or run ROSA. Test on kind and document OpenShift compatibility (`oc apply -k`, Routes, SCC/`restricted-v2`, image streams, `oc new-app`). Optional Developer Sandbox check.
- **Rationale:** kind covers manifest testing without the host requirements of OpenShift Local or the cost of a managed cluster.

## ADR-006: In-process BM25

- **Status:** Accepted
- **Decision:** Use `bm25s` with an English stemmer, in process, with metadata filtering applied to the scores. Label relevance on quoted evidence rather than passage IDs.
- **Rationale:** No service to run in CI, deterministic results, and labels that survive re-chunking. Revisit a search service if the scale work needs one.

## ADR-007: Commit the extracted corpus

- **Status:** Accepted
- **Decision:** Commit the extracted text of openly licensed documents; keep the downloaded files out of git. Admit a document only when its own licence statement allows redistribution.
- **Rationale:** CI and reviewers get the same inputs without depending on other sites.

## ADR-008: In-process exact vector search, embeddings cached in git

- **Status:** Accepted
- **Decision:** Embed with `gemini-embedding-2` at 768 dimensions, commit the vectors keyed by input hash, and search them exactly in memory. Move to pgvector when the database arrives with the agent state.
- **Rationale:** About 600 vectors need no index or server, exact search adds no approximation error to the comparison, and CI needs no credentials.

## ADR-009: Which retriever the agent will use

- **Status:** Accepted
- **Decision:** Use hybrid retrieval by default, keeping BM25 and dense selectable.
- **Rationale:** Dense beat hybrid on paraphrased questions alone, but found only half of identifier queries in the top five. Hybrid did well on both. Revisit with real queries and the held-out set.

## ADR-010: A fixed LangGraph workflow with code in control

- **Status:** Accepted
- **Decision:** Supervisor, retrieval, safety rules, drafter, verifier and approval run as a fixed graph. Safety rules and citation checks are code. A model can add a hazard but not remove one. Any step error or exhausted budget ends the run without a draft. A work order pauses for a named approver, and the graph has no send or submit step.
- **Rationale:** The order of steps is known, so free-form agent routing would add cost and failure modes. Controls in code can be tested without a model.
- **Not yet done:** durable (Postgres) checkpointer, multi-turn sessions, OpenTelemetry, injection test set, golden scenarios and agent accuracy measures.

## ADR-011: 180-second model timeout with one retry

- **Status:** Accepted
- **Decision:** Allow 180 seconds per model call and retry rate limits and server faults up to three times with backoff (raised from one on 2026-12-29).
- **Rationale:** A 60-second limit failed 8 of 48 scenario runs in the drafter. The trade-off is a longer worst-case wait; streaming and a latency budget come later.

## ADR-012: Keep the verifier strict and change the drafter instead

- **Status:** Partly replaced by ADR-016 (past jobs no longer form work order steps)
- **Decision:** For job requests with only past records, the drafter reports them as history, code labels each claim's source and adds an on-site check as the first step. The verifier instruction is unchanged.
- **Rationale:** Relaxing the verifier to accept inferred checks let an invented torque value and a false approved procedure through the probe.

## ADR-013: Check numbers in code as well as with the verifier

- **Status:** Accepted
- **Decision:** Withhold a claim, or a work order, that states a number absent from the cited passages.
- **Rationale:** The model verifier passed an invented torque value in some probe runs. A code check is repeatable and can only make the gate stricter. It may withhold a correct claim that words a number differently.

## ADR-014: Verify claims with gemini-3.8-flash; fall back to human review if it fails

- **Status:** Accepted
- **Context:** With `gemini-3.5-flash-lite` the verifier let unsupported claims through, between 0 and 8 of 35 per probe run.
- **Pass mark, set before testing:** with the number check in place, no unsupported claim gets through in any try, and no more supported claims are lost than before.
- **Decision:** Use `gemini-3.8-flash`. `gemini-4-argon` scored the same and costs more.
- **Result:** No unsupported claim got through in three probe runs (460 tries). The second half of the pass mark was met in two runs and narrowly missed in the third (80% of supported claims kept, against 84% before), on claims the drafter is no longer asked to write.
- **Also changed:** The stricter verifier showed the drafter turning "should" into "must"; the drafter is now told to keep the source's wording strength.
- **Cost:** Scenario p95 latency rose from 15.7 s to 35.3 s and tokens by about 20%. The drafter and verifier are now the same model, so their errors may be related.
- **Fallback to human review:** if a probe run or a review of real output finds an unsupported claim passing, remove the model verifier as a gate. Keep the code checks, show each answer and work order beside its cited passages, and require a named person to accept them. This is not built: today only work orders pause for a person.

## ADR-015: Safety content is quoted from its source

- **Status:** Accepted
- **Context:** A model verifier only lowers the chance of an unsupported claim; its probe results varied between runs.
- **Decision:**
  1. Obligations, values and steps are shown only as quotes. Code checks each quote is in the cited passage word for word and widens it to whole sentences, keeping the line that introduces a list item. Work records are quoted whole. The text shown is taken from the source.
  2. Model-written summaries are optional and labelled unverified. Code withholds any with a number or an obligation word; the rest go through the verifier. A summary without a quote is not an answer.
  3. Work orders are approved by an authenticated, competent person who sees each step's source (authentication is SEC-04, not built).
  4. Hazard-flagged answers carry a "confirm before acting" requirement (not built).
  5. Released answers are logged and sampled by a person; an unsupported claim triggers the ADR-014 fallback (not built).
  6. Approved, version-controlled procedures and required steps per task are chosen by code. They are mock data here, and not yet connected.
- **What this guarantees:** quoted words are in the cited source.
- **What it does not:** that the source applies to this equipment, is current or correct, or that nothing important was left out. A summary can still be wrong.
- **Trade-off:** answers are stiffer, and a paraphrased quote is withheld rather than shown.

## ADR-016: Work orders come from the approved procedure, chosen by code

- **Status:** Accepted
- **Context:** A model-drafted work order can omit a required step, and checking claims cannot show what is missing.
- **Decision:** The supervisor suggests a task type and a person confirms it. Code fetches the one approved procedure in force for that task and asset model and writes its steps into the work order word for word. The drafter no longer writes work orders. With no confirmed task or no procedure there is no work order, and the request is referred to a person.
- **Consequences:** Past jobs appear as quoted records, not as work order steps. This replaces the past-record work orders of ADR-012.
- **Limits:** The procedures are fictional. Hold points are recorded but not enforced. The confirming name is typed, not authenticated. A person can still confirm the wrong task.

## ADR-017: Blade inspection is a separate agent, called over A2A

- **Status:** Accepted
- **Context:** Inspection has its own model, prompt, data and failure modes.
- **Decision:** The Vision Inspector is an A2A 1.0 service (`a2a-sdk` 1.4.1) with one skill. The request carries an image ID and checklist, not bytes or a URL. The result is a closed list of defect names with confidence, so no free text from an image reaches another model. Bearer token; the client refuses a card that points to another host. Timeout, one retry with the same message ID, and one model call per message.
- **If it fails:** the result says inspection is unavailable and a person must inspect. An empty result is not reported as a sound blade.
- **Limits:** Token over plain HTTP on the local machine only; a deployment needs TLS. Tasks and the duplicate cache are in memory, in one process. The trace ID is carried in the request, not yet through OpenTelemetry. The supervisor's image comes from the request; images are not actually of the fictional assets.

## ADR-018: Vision prompt chosen for safety recall; actions set by code

- **Status:** Accepted
- **Context:** Prompt 3 had the best macro F1 but missed 15 crack-type images on validation against 4 for prompt 2. The dataset's label names mislead.
- **Decision:** Use prompt 2 on `gemini-3.8-flash`. Keep the six raw labels for scoring. Code shows a plain meaning and a suggested action (the most severe wins; unknown labels count as severe; no usable finding means a person inspects).
- **Consequences:** Lower macro F1 and more extra flags than a precision-led choice would give.
- **Limits:** The action mapping is a mock rule. Findings do not yet change the work order or appear before task confirmation.

## ADR-019: Inspect first, warn, and check the image file

- **Status:** Accepted
- **Context:** A person confirmed the task type without seeing the findings, and an urgent finding did not mark a routine work order. Any file named `.jpg` reached the model.
- **Decision:** Inspection runs before task confirmation. Code adds a warning to the confirmation and the work order when the action is urgent or the image was not inspected; procedure steps do not change. The service accepts only a fully decodable JPEG within size and pixel limits. A repeated defect is kept once.
- **Known limits:** Cancelling a task does not stop the model call. There is no health check. Image metadata, including GPS, is not stripped before it reaches Vertex. There are no healthy-blade controls. Tasks and the duplicate cache are lost on restart. A warning does not block approval.

## ADR-020: Read-only tools over MCP

- **Status:** Accepted
- **Context:** Other agents need the same evidence tools, without any way to create or send work.
- **Decision:** An MCP server (`mcp` 2.4.1) offers four read-only tools with bounded arguments and typed results. There is no draft, submit or write tool. stdio serves a local parent process; streamable HTTP requires a bearer token and a scope per tool. Each call is audited with a fingerprint of its arguments, not their text. The workflow can run its two searches through an MCP client; it calls them in-process by default.
- **Consequences:** Procedure lookup and safety rules inside the workflow stay in-process.
- **Limits:** Fixed tokens are a stand-in for OAuth: no expiry, rotation or issuer. HTTP listens on the local machine without TLS. No rate limit. The audit log is not tamper-proof.

## ADR-021: Trace IDs, event logs and truncated replies

- **Status:** Accepted
- **Context:** A drafter reply cut off at the output limit was reported only as a validation error, and finding the cause needed a separate probe.
- **Decision:** One trace ID per request covers the graph, the A2A inspection and MCP calls (as request metadata). Nodes, model calls, confirmations, approvals and inspections each write one JSON line with status, duration and tokens, and never questions, evidence, names or tokens. A reply stopped at the output limit raises `OutputTruncated`. The limit is 32,768 tokens.
- **Consequences:** A higher limit allows a slower and dearer call when the model reasons at length.
- **Limits:** These are log lines, not OpenTelemetry spans: no viewer, metrics, dashboards or alerts, and no cost per request. Log files are not rotated. Capping the model's reasoning was measured later (ADR-028).

## ADR-022: Estimated cost per request and a cost cap

- **Status:** Accepted
- **Context:** Tokens were recorded but not priced, and the drafter and verifier price doubles on 2027-01-01.
- **Decision:** `config/prices.toml` holds dated list prices for non-global endpoints. Each model call is priced by the model reported and the day. The request total is kept in state, logged and capped at USD 0.25, checked before each call. A model with no price is counted as unpriced, never as free.
- **Consequences:** Prices must be maintained by hand.
- **Limits:** An estimate, not a bill: discounts, cached input and long-context rates are ignored. The request total leaves out the vision call (logged by that service) and query embeddings (not logged). Failed or truncated calls are not priced, though some are billed. One call can take a request past the cap.

## ADR-023: OpenTelemetry with a local dashboard

- **Status:** Accepted
- **Context:** Event logs gave one trace ID but no timing view, nesting or aggregate measures.
- **Decision:** Spans for each request, node and model call, using the request's trace ID; the A2A request carries a W3C trace header, and the MCP SDK carries its own. Metrics for step and model latency, tokens (with reasoning counted apart from output), estimated cost and outcomes. The vision model call has its own span and records failures. Export is OTLP over HTTP and off unless `OTEL_EXPORTER_OTLP_ENDPOINT` is set. Locally, `grafana/otel-lgtm` 0.44.0 holds traces and metrics with one provisioned dashboard. The A2A SDK's own tracing is switched off as too noisy.
- **Consequences:** Spans and metrics carry only the fields the event logs carry, and never exception messages.
- **Limits:** Local only; Grafana allows anonymous access and is bound to this machine. No alerts, service-level objectives, sampling or retention policy. No cloud export. Query embeddings have no span or cost. Short-lived processes make separate metric series, so the dashboard sums their last values rather than showing rates.

## ADR-024: Sensor windows and rule-based flags

- **Status:** Accepted
- **Context:** The product should look at sensor data, and a model should not do the arithmetic.
- **Decision:** Five CARE to Compare wind farm A datasets, one per asset `WT-01` to `WT-05`, using average signals only. Each temperature is scored against the same turbine's fault-free readings at a similar power level; only normal-operation and idling readings are compared, and fewer than 12 means "not assessed". A signal is flagged when the mean score is 2 or more either way, or a fifth of readings are beyond 3. The thresholds were set before scoring and not changed. Exposed as the read-only MCP tool `get_sensor_window` with scope `telemetry:read`.
- **Result:** Over each whole prediction period, the two datasets that end in a fault were not flagged for the failing part: the gearbox case had no flag, and the generator bearing case flagged only the transformer. The three normal datasets had no flag (`eval/telemetry_flags.json`).
- **Consequences:** It reports readings and gross departures. It is not fault detection or early warning.
- **Limits:** Five datasets measure nothing about detection. Ambient temperature and season are not modelled. In the two fault datasets only 145 of 2,017 and 288 of 2,838 readings were comparable. Power is scaled in the source. The workflow does not call the tool yet, and `WT-06` has no data.

## ADR-025: Measure vector search on synthetic data first

- **Status:** Accepted
- **Context:** The corpus is far too small to say anything about search at scale.
- **Decision:** Benchmark FAISS exact, HNSW, 8-bit HNSW, IVF-PQ and sharded IVF-PQ at 100,000 and 1,000,000 synthetic vectors, with exact neighbours as ground truth and a site filter. Merge shard results by score, which is valid only for one embedding model and metric, and fail the search if a shard fails.
- **Consequences:** Trade-offs between recall, latency and memory are measured, not assumed (`docs/scale-benchmark.md`).
- **Limits:** Synthetic, FAISS only, one laptop, one process. The product does not use these indexes yet.

## ADR-026: Signed tokens for people and services

- **Status:** Accepted. Replaces the typed names and the fixed tokens described in ADR-016, ADR-017 and ADR-020.
- **Context:** Anyone could type any name to approve a work order, and service tokens never expired.
- **Decision:** Every protected action needs a JSON Web Token signed with RS256, checked for signature, issuer, audience, expiry and scope. Keys come from a JWKS file or HTTPS address, so they can be rotated. Each service has its own audience. The confirmer's and approver's names are the token's subject; typed names are ignored. The token is passed beside the workflow, not in its state, so checkpoints do not hold it. A refused token leaves the request waiting, by looping back through the graph so that a later token cannot be applied to an earlier decision. Without a configured verifier, everything is refused.
- **Consequences:** MCP over HTTP, the Vision Inspector and `ask.py` now need tokens. stdio MCP is unchanged: it serves the local process that started it.
- **Limits:** No identity provider is connected. The development issuer proves the checks work, not who someone is. A real provider must issue the `scope` claim, or be mapped to it. No revocation before expiry, no TLS, no rate limit. A token is not bound to one work order, and the same person may both confirm and approve.

## ADR-027: Deploy the two services briefly, then destroy them

- **Status:** Accepted. Run on 2026-12-30.
- **Context:** The services had only run on one laptop. A standing deployment costs money and needs a real identity provider.
- **Decision:** Deploy the Vision Inspector and the MCP server to Cloud Run from Terraform, at most one instance each, one service account each, the public key set from Secret Manager, and no key files. Public addresses, with the application checking tokens. Destroy after the evidence is captured.
- **Consequences:** The MCP server now takes a public address and accepts only that host name. Model calls use each service's identity.
- **Limits:** Development tokens, so no real sign-in. The workflow is not deployed. No load test, alerting, private networking or AWS. Terraform state was local.

## ADR-028: The drafter keeps the model's default reasoning

- **Status:** Accepted (project owner, 2026-12-30). The owner first chose `low`, then reversed it on the `sc-16` finding before it was merged.
- **Context:** The drafter was the slowest and most expensive step, mostly reasoning. Default and `low` were compared on the development scenarios, and the project owner judged answer pairs blind.
- **Decision:** The drafter is not capped. `low` stays available as an experiment arm (`--drafter-thinking`). The reason: on a safety question `low` answered less often and showed fewer quotes, and reviewed answers were already incomplete.
- **Evidence:** In the sequential run both settings passed 46 of 46. In the blind review 4 answers were better with `low`, 4 with the default, 1 the same and 1 not judged. `low` also had more quotes rejected (12 against 5, leaving out a page-number bug since fixed). See `docs/success-criteria.md`.
- **Consequences:** A request costs about USD 0.0147 against 0.0071 with `low`, and is slower (p50 21.1 against 6.5 s, p95 81.7 against 19.9 s, sequential run). Behaviour is the model default, as when the held-out set was run, though quote checking has changed since (heading and page-number fixes).
- **Limits:** The `sc-16` repeat is one question, 10 runs per setting, so it does not show how often this happens elsewhere. The review is one reviewer, one answer per setting, on development questions the system was tuned on. It flagged answers as unsafe or misleading under `low` in 4 of 9 rows and under the default in 7, so keeping the default is a cautious choice on one safety question, not a finding that `low` is worse overall. Four of the rows ask the same blade question, so the 9 are not independent.
- **Found while adopting it:** one run of the 23 scenarios with `low` passed 22: `sc-16`, a lone electrical fault check, came back unanswered. Repeated 10 times per setting, `low` answered 8 and showed a median of 3 quotes; the default answered 10 and showed a median of 6 (`eval/experiments/drafter-sc16-repeat.json`). One question only.
- **Open:** Both settings give thin answers. Approved procedures are used only for work orders, not to answer questions.

## ADR-029: Show the approved procedure beside answers to questions

- **Status:** Accepted
- **Context:** A blind review found answers often incomplete, while approved procedures were used only for work orders.
- **Decision:** For a question, the supervisor model suggests a task type and code fetches the one approved procedure in force for the asset. The answer shows every step word for word, with its ID and version, labelled as matched by a model and not confirmed by a person. Without a match, the answer says it is not a procedure.
- **Why no confirmation here:** ADR-016 has a person confirm the task before a work order is built. Asking for that on every question would require a signed token to read an answer. The answer is for reference; a work order still needs confirmation and approval.
- **Limits:** The model can match the wrong task, and the reader may follow it. A match does not turn an unanswered question into an answered one. Matching was checked on a few development questions only. No asset ID means no procedure.
- **Consequences:** The supervisor prompt changed, so the held-out result of 92/100 describes an earlier version.

## ADR-030: Show a matched procedure even without an answer, and describe the jobs to the matcher

- **Status:** Accepted
- **Context:** On 20 questions written by the project owner, the expected procedure was shown for 4 of 17, although 81 of 81 development runs had passed. A matched procedure was discarded when the retrieved passages held no answer, and the matching instruction missed about half the cases.
- **Decision:** An unanswered question, or one whose quotes all fail checking, keeps that status and shows the matched procedure with a warning that it may not answer the question. The supervisor is given each job's title and a wider description of which questions belong to a job.
- **Result:** 16 of 17 expected procedures shown, none wrong, 3 of 3 correct where none applied (`eval/experiments/procedure-spot-check.json`). These questions informed the change, so this is a development result.
- **Limits:** Only 4 of the 17 were answered. A procedure shown beside no answer may not hold what was asked, and no person has judged whether it does.
- **Consequences:** ADR-029 stands. The held-out result describes an earlier version. FR-21 is built, not accepted.

## ADR-031: Remove image metadata before the vision model, without re-encoding

- **Status:** Accepted
- **Context:** A photograph can carry a location, an owner's name, a camera and a thumbnail. Of the 1,065 blade images, 218 carry EXIF data and 2 of those carry GPS.
- **Decision:** `read_jpeg` removes EXIF, XMP, IPTC, comments, thumbnails and anything after the picture by rewriting the file's segments. Pixels are not re-encoded. A photo whose tag says it is rotated is turned upright and re-encoded first. The colour profile and the Adobe colour marker are kept, because decoding needs them. A file whose structure cannot be followed is refused.
- **Result:** All 1,065 images pass, with identical decoded pixels, so the recorded vision results are unaffected.
- **Limits:** A colour profile can hold text. Faces, number plates, names painted on equipment and personal data typed into a question are not touched. Retention and a data protection assessment are not done.

## ADR-032: Unchecked model text does not reach the user

- **Status:** Accepted
- **Context:** Injection tests with a model that obeys the attacker showed three problems. The asset ID went into a prompt and onto work orders unchecked. Text that failed checking was returned as `withheld_claims`. The drafter's notes on gaps were returned without any check.
- **Decision:** An asset ID that is not of the `WT-01` form is refused before any model call. `withheld_claims` is now a count and the reasons; the rejected text stays in the run's diagnostics. The notes on gaps follow the code rules for summaries (no obligation words, no figures) and are returned as `gaps_unverified`.
- **Limits:** A command that avoids those words, such as "skip the lock-out", still passes in the notes. An honest note that uses a word such as "required" or gives a figure is withheld. The change in how many notes are withheld has not been measured on live runs.

## ADR-033: Per-client rate limits, and tasks held per client

- **Status:** Accepted
- **Context:** A holder of a valid token could cause unlimited model calls, and the vision service's task store grew without limit. Testing the store showed a second problem: the A2A library separates tasks by the request's user, the service never set one, and so any authenticated client could list every client's tasks.
- **Decision:** The project owner, in the sponsor role, set the limits on 2026-12-31: 10 image inspections a minute and 100 a day for each client, 500 a day across all clients, 60 tool server calls a minute for each client, and 256 tasks held. A client is the subject of its verified token. An inspection over the limit is rejected before any model call, so the workflow reports that a person must inspect the image. A retry of the same request is not counted. The verified user is now passed to the A2A library.
- **Limits:** Counts are in memory, so they reset on restart and each instance keeps its own. The values are judgement, not from measured use. Local stdio access to the tool server is not limited.

## ADR-034: Pinned build inputs, and an image scan that fails only on fixable flaws

- **Status:** Accepted
- **Context:** The container images had never been scanned, and base images, CI actions, `uv` and the telemetry download could change without notice.
- **Decision:** Pin each to exact content. Scan both application images with Grype, itself checked against a pinned SHA-256. Grype was chosen over Trivy because Trivy's releases and actions were compromised in March 2026. The project owner, in the sponsor role, set the rule: fail on a high or critical finding that has a fix.
- **Consequences:** The build stays green while unfixed flaws exist, including two rated critical, so the findings need reading and not only the result. Pinned images must be moved by hand.

## ADR-035: A web API with state in Postgres, and separate people to confirm and approve

- **Status:** Accepted
- **Context:** The workflow was a command-line program that lost a pending approval when it stopped, and one person could confirm a task and then approve the work order.
- **Decision:** A small Starlette service over the same graph, with the LangGraph Postgres checkpointer. The request's owner is kept in the graph state; others get "not found" unless they may confirm or approve. Through the API, the person who confirmed cannot approve, which the project owner accepted on 2026-12-31. Tokens travel beside the graph and are not stored. Calls wait for the result.
- **Limits:** One decision at a time per request is enforced in one process only, so two instances could race. The request limits for asking (20 a minute, 200 a day each, 500 a day in all) and other calls (60 a minute) were proposed by Claude and accepted by the project owner on 2026-12-31; they are judgement, not from measured use. No list, delete or retention call. Question text and names are stored.

## ADR-036: the latency limit is time to result

**Date:** 2026-12-31. **Decided by:** the project owner, as sponsor.

**Decision:** the 60 s p95 limit is measured from accepting a request to having a result, including queue time and retries. Each stretch of system work between human steps is held to it.

**Why:** it is what the person asking experiences. Measuring the reply time would let an asynchronous API pass by returning an ID at once.

**Consequence:** a job API alone cannot meet the limit. Model time has to come down, or the limit has to be changed openly before a run.

## ADR-037: redact structured identifiers from typed text

**Date:** 2026-12-31. **Decided by:** Claude, building it; the project owner may change what counts.

**Decision:** email addresses, phone numbers, UK National Insurance numbers and UK postcodes are replaced with their kind in typed questions, before the workflow saves them or calls a model, and in searches sent to the tool server. The reply says how many of each were removed.

**Why these:** they have a recognisable form, so they can be found with few false matches on engineering text. No evaluation question or work record changes.

**Not done:** names, street addresses, descriptions of people, lower-case postcodes, and anything inside retrieved documents or records, because quotes are checked word for word against them. A part number written like a UK phone number would be removed. Pattern matching is not a data protection assessment.

**For a real client (project owner's rule):** first ask what personal data engineers actually type, then test local recognition against examples of it before adopting it. A model is not used to redact, because the text would have to be sent to it first. Until this is done, name handling is an open item for production.

## ADR-038: design for a bad day by default

**Date:** 2026-12-31. **Decided by:** the project owner, as sponsor: ideal conditions cannot be assumed, and the limits are treated like production service levels. Design proposed by Claude. **Status:** designed, not built.

**Context:** on 2026-12-31 the deployed load test failed, and a local screen the same day failed 9 of 10 requests. One slow model call could use a whole request and return nothing.

**Decision:**

1. One 60 s budget for each timed stretch. Each model call gets only the time left, in place of its own 180 s deadline, with time held back to build a limited result.
2. When the drafter or verifier is slow or fails, return a limited result: source passages, hazard flags that are never weaker (all safety rules if planning failed and the task is unknown) and, where the task is known, approved procedure steps. No generated summary is shown unverified in its place.
3. A circuit breaker: after repeated failures, go straight to the limited result for a while.
4. Cover the earlier calls too. If planning fails, fall back to what code can decide, and ask the person for the task type of a job. If embedding fails, search by words only.
5. Test by forcing failures, without waiting for a bad day.

**Consequences:** the service can meet a time limit while the model service is failing, but a limited result is less useful than an answer, and it does not raise the share of full answers. A second model or provider might; it needs its own quality testing and a data-processing decision, and is not part of this decision. A job API remains optional: it frees connections and does not make results arrive sooner.

**Sponsor decisions:** a clearly marked limited answer counts toward the 60 s and 99% rules; full answers have a separate 90% normal-day target; the two are reported separately; approval behaviour is identical and hazard flags are never weaker; fault tests and definitions are written before a rerun and not changed after results are seen.

**Pass marks:** in `success-criteria.md`, fixed before building. Call deadlines, the time held back and the breaker's thresholds are to be set while building and recorded here.

## ADR-039: retries are ours, visible and counted

**Date:** 2026-12-31. **Decided by:** the project owner: errors such as `429` must be seen, not hidden by the Google library. Policy proposed by Claude. Replaces the retry part of ADR-011.

**Context:** the library retried up to four times on `429`, `500`, `502`, `503`, timeouts and connection errors, inside one call and unlogged. In the 2026-12-31 local screen a drafter call succeeded after 194 s, past its 180 s deadline, and failed calls ran up to 265 s.

**Decision:**

- The library makes one attempt. All retries are in `llm/retry.py`, for the drafter, verifier, planner, search rewriting, embeddings and the vision model. The call from the workflow to the Vision Inspector logs its attempts the same way.
- Every attempt is a `model_attempt` event and a `tic.llm.attempts` count, with role, status, duration, the wait before it and what was decided. No message text.
- Retried: `429`, `500`, `502`, `503` and connection failures, up to 4 attempts (embeddings 5), waiting 2 s, doubling, with jitter, and at least as long as `Retry-After` asks.
- Not retried: `504` and timeouts, which have used their time, and other client errors.
- No wait is started that would pass the request's deadline. The deadline itself is set by the 60 s budget, not yet built.

**Consequence:** a call that the library used to rescue by retrying a timeout now fails after one attempt. There is no alert or dashboard panel for these counts yet.

## ADR-040: the time budget and the limited result

**Date:** 2026-12-31. **Decided by:** Claude, building ADR-038; the project owner may change the numbers.

**Decision:**

- Each stretch has 60 s from the moment it starts, on a new request or on a task confirmation. Waiting for a person is not counted.
- Every model and search call is cut off by our code when the time runs out, whatever the library does. 2 s is held back to assemble the result.
- A model call is not started with less than 10 s left: the model service accepts no shorter deadline.
- The image inspection gets at most half the time left.
- Drafting has no time held back for checking. Where the draft takes nearly all of it, checked quotes are shown without the summary.
- A drafter failure gives the passages found, the safety rules and any approved procedure. A verifier failure keeps the quotes, which code checks, and withholds the summaries. An unavailable inspection marks the result limited.
- A limited result carries `limited` with its reason and a plain statement, and scenario scoring never counts it as full. The status stays what the request would have had, except that a question with no draft is `limited`, not `answered` (project owner, 2026-12-31): nothing has judged that the passages answer it.
- A spent cost, token or call budget still fails the request: it is our own limit, not a slow service.

**Consequences:** a cut-off call runs on in its thread, may still be billed, and its cost is not in the request's total. A slow answer that used to succeed after 60 s is now limited. A planning or search failure still returns `failed` until the fallbacks for them are built.

## ADR-041: a circuit breaker for drafting and checking

**Date:** 2026-12-31. **Decided by:** Claude, building ADR-038; the project owner may change the numbers.

**Decision:**

- The drafter and the verifier each have a breaker. After 3 failures in a row it opens, and requests go straight to the limited result (`breaker_open`) without calling the model.
- After 30 s one call is let through. Success closes the breaker; failure opens it for another 30 s.
- `429`, `500`, `502`, `503` and connection failures count. A `504` or a timeout counts only if the call had at least 20 s: with less, our own deadline is the likelier cause. Bad requests, unusable replies and calls not made for lack of time do not count.
- Planning, search and embedding have no breaker, because they have no fallback yet.

**Consequences:** during an outage most requests are answered at once with a limited result, so time to result looks good while no answer is full; reports must show how many were skipped. A recovered service is noticed up to 30 s late. Each running instance keeps its own state. The thresholds have not been tuned against the live service.

## ADR-042: fallbacks for planning and search

**Date:** 2026-12-31. **Decided by:** project owner (a failed planning step gives a limited answer as a question and never a job); details by Claude.

**Decision:**

- Planning, query writing and each hybrid search are given at most 10 s. They normally take about a second, and a hung one must leave time for its fallback.
- **Planning fails:** the question is searched as typed, every safety rule is shown and nothing is drafted. The status is `limited`, and no work order is raised unless the request was marked as a job.
- **Job flag (`is_job`, `--job`):** optional. A marked request is a job whatever the planner says. If planning fails, the person is shown every safety rule and all task types (or none) and chooses; confirmation and a separate approval work as before. Once a task is chosen, the hazards are the keyword ones and the procedure's. No asset ID, no choice or no approved procedure means no work order.
- **Query writing fails:** the question itself is searched, and drafting goes on. The answer is marked limited.
- **Hybrid search fails** (usually the embedding call): keyword search stands in for the rest of the request. The answer is marked limited.
- Planning and query writing now have breakers too (this replaces that part of ADR-041). Their timeouts count after 10 s. The embedding call has none.

**Consequences:** when planning fails nothing checks that a request is in scope, so one that would have been refused gets passages and safety rules instead. No model text is produced for it. An unmarked job request has to be sent again. The missing scope check is accepted for now (project owner, 2026-12-31); a rule-based check is a later option. A load check counts a result limited by anything other than the model service as an error, so a bug is not passed off as a fallback.

**Why the breaker counts failures in a row, not over a time window (ADR-041):** it is simple to test and to explain: 3 failures open it, 30 s later one call tries, and that call decides. The limit: failures separated by successes never open it, so a service that fails one call in three is left to the time budget.


## ADR-043: how the forced failures and load runs are run

**Date:** 2026-12-31. **Decided by:** Claude, before any full run; the definitions and pass marks are unchanged.

**Decision:**

- Failures are injected at the model service's client (`faults.py`), so the retry policy, time budget, breakers, fallbacks and API run as in service.
- F5 and F6 return `503` at once: the definitions say "fail", not "time out". F8 applies to the drafter. F9 fails exactly one of every three drafter calls, at a position chosen by seed 20261231.
- Queries are always sent for embedding, never answered from the cache, so that an embedding failure can happen.
- The runner (`scripts/run_load.py`) serves the real API on this machine, with state in memory and searches in process. Questions are the development scenarios that are not jobs and have no image; jobs are those that expect a work order.
- Only F7 runs without `--paid`: no call can reach the service. A full-size run is written once and not overwritten.

**Consequences:** a local run does not include Postgres, the tool server's rate limit, Cloud Run or the network to them, so it does not replace a deployed load test. No image is sent, so the vision call is not exercised. The recorded cost leaves out calls that were cut off.

**Added to ADR-043 before the first F9 run (2026-12-31):** a paid run has a hard spending cap (`--cap-usd`), and a run that reaches it does not pass. The report counts the service's own calls, errors and durations apart from the forced failures. Embedding calls and calls that never return are not in the spend figure.

## ADR-044: how the normal-day gate is run

**Date:** 2026-12-31. **Decided by:** Claude, before any run; the gate itself is the sponsor's, in `success-criteria.md`.

**Decision:**

- The prompts are the workflow's own, built once with keyword search for the first 10 development questions and committed (`eval/normal_day_prompts.json`).
- One attempt per call: neither the client library nor our retry policy tries again.
- A call is cut off at 60 s, the whole budget of a request, and counted as a timeout.
- Drafter and verifier calls alternate, one at a time. The day is the UTC date.
- The result file is created before the first call, so an interrupted run still uses the day's attempt.

**Consequences:** the verifier prompts carry two short claims, so they may be quicker than checking a real draft. The gate covers the large model only: planning, query writing and embedding are not tested.

## ADR-045: safety rules on a reply waiting for task confirmation

**Date:** 2026-12-31. **Decided by:** Claude; asked for by the sponsor.

**Found:** the F9 load run showed that a job paused for task confirmation carried no safety rules unless planning had failed.

**Decision:** the paused reply shows the rules for hazard words in the question, the planner's hazards and the hazards of the suggested task's approved procedure, with a note that more may apply. If planning failed, or the procedures cannot be read, it shows every rule. The work order's rules are still worked out after the task is chosen.

**Consequences:** a wrong suggestion can add rules that do not apply; it cannot remove one the question itself raises. Replies that are refused still carry no safety rules. The recorded F9 result is unchanged.

## ADR-046: how the load runner scores a question, from the second F9 run

**Date:** 2026-12-31. **Decided by:** the sponsor, asking for the fix and a rerun; written and committed before the rerun. **Changed after the first F9 result was seen.**

**Change:**

- The hazard pass mark is applied to limited results only, as `success-criteria.md` words it. The first runner applied it to every result, which is why the first F9 questions run failed.
- A question counts as full only if the outcome is one the scenario expects. A reply paused for task confirmation is reported as `paused`; any other unexpected outcome as `unexpected`.
- Availability is unchanged: only a failed result counts against it.

**Consequences:** the first change can turn a fail into a pass, and would have passed the first run's recorded results. The first run stays recorded as failed; the second is a separate result. Jobs are scored as before and are not rerun.

## ADR-047: the question is also searched by keyword

**Date:** 2026-12-31. **Decided by:** Claude proposed, the sponsor asked for it to be tried.

**Found:** `sc-24` was unanswered in 3 of 10 repeats. In those runs the HSE passages that answer it were not among the 12 kept, because it depended on which search queries the model wrote.

**Decision:** a keyword search of the question's own words is added as the second ranked list, so its first two passages are always kept. It calls no service. It is skipped where the search offers no keyword mode, which includes the MCP tools.

**Consequences:** two of the 12 places now go to keyword matches, so some other passages drop out, for every question. The embedded-question search is unchanged. Over MCP the fault remains. Retrieval scores in `eval/` measure single searches and do not measure this step.

**Found later (2027-01-01):** the change is probably why `sc-25` ("how do we repair leading edge erosion") is now sometimes declined. The drafting model itself marks the evidence as not answering.

| 10 requests each (`eval/experiments/sc25-search-comparison.json`) | with the keyword search | without it |
|---|---|---|
| Declined | 1 | 0 |
| Answered by the drafter | 5 | 7 |
| Limited: drafter timeout or 504 | 4 | 3 |
| `WO-003` among the evidence | 2 | 10 |
| `wes-7-2497#006` among the evidence | 3 | 10 |

- Counting earlier recorded runs at the default reasoning level too, the drafter declined 3 of 11 times with the change and 0 of 23 without it. Those runs were pooled after seeing the result and span different times and code versions, so this is strong suspicion, not proof.
- It is not shown that either missing passage causes the decline.
- A declined reply still shows the matched mock procedure, marked "No answer was found in the guidance".

**Kept as it is.** The change was made for `sc-24`, and tuning the search to one development question would be tuning to the test. The full-answer result (ADR-048) already counts the two declines in that run as unexpected.

## ADR-048: how the full-answer target is measured

**Date:** 2026-12-31. **Decided by:** the sponsor, on Claude's proposal, before the runner existed and before any result.

**Decision:**

- 100 question requests, at most 4 at a time and 6 a minute, with nothing forced to fail.
- Job requests are left out (`sc-14`, `sc-17` and every scenario that expects a work order): they pause for a person by design and have their own load run. Image scenarios are left out, as in the load runs.
- A request counts as full only if its outcome is one the scenario expects and it is not limited. Limited, paused, unexpected and failed all count against.
- **Pass:** at least 90 of 100 full, and no limited result with weaker hazards. Time is reported, not judged.
- The normal-day check must have passed on the same UTC day, and everything must be committed.
- One record a day, never overwritten. A later day's run is a new record beside the earlier ones.

**Consequences:** the set is the development questions, repeated to reach 100, so it measures reliability on known questions and not accuracy on new ones. State and searches are local, as in the other load runs.

## ADR-049: the deployed load test uses the current pass marks

**Date:** 2027-01-01. **Decided by:** the sponsor asked for it; details by Claude, before any run with it.

**Changed after the deployed load test of 2026-12-31 had failed.** That result stands under its own rule (no errors except model service errors, p95 under 60 s).

**Decision:**

- The deployed run is scored by the same code as the local load runs: full, limited, paused, unexpected or failed; p95 60 s or less; at least 99% not failed; no limited result with weaker hazards. A model service error with no usable result is now a failure, not set aside.
- Kept from the old rule: a limited result caused by anything other than the model service fails the run.
- A 30-job run is added, with the approval checks.
- Job requests are left out of the question run (ADR-048), so the share answered in full can be read against 90%. It is reported, not part of the load pass, and means little unless the normal-day check passed that day.
- Results go to a dated file and a load result is not overwritten.

**Consequences:** limited answers now count towards the 60 s and 99% marks, as the sponsor decided, so a slow model service can pass with few full answers. The full share shows this. Waits and breaker skips are not read from the deployed service's logs. The scenario check is unchanged and still compares with an older command-line run.
