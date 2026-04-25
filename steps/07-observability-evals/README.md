# 07 - Observability and Evals

Observability shows what the agent did. Evals tell you if it did it correctly. Without both, you are flying blind in production.

A cost dashboard tells you a ticket cost $0.021. Observability tells you which turn was expensive and why. Evals tell you whether the agent actually followed your refund policy. In production, teams look at all three together — a trace with its cost breakdown and its eval score, on the same screen.

This step adds both. The agent creates a session-level trace in Langfuse for each ticket, with nested spans for RAG, memory, guardrails, and each agent turn. A separate eval script scores those traces against the policies from step 01.

## What is Langfuse

Langfuse is an open-source LLM observability platform. It captures traces of every request — each LLM call, each tool call, tokens in, tokens out, latency, cost. It runs self-hosted via Docker. It also supports eval scoring, so you can attach pass/fail scores to traces and filter by quality in the dashboard.

The step 07 agent wraps the step 06 logic with Langfuse SDK instrumentation. Each ticket gets one trace with nested spans — not one trace per API call.

## Infrastructure note

This step adds approximately 6 containers on top of the existing stack (PostgreSQL, ClickHouse, Redis, MinIO, Langfuse web, Langfuse worker). Total running containers across all steps reaches roughly 10.

Recommended minimum: 16GB RAM. If containers are slow to start or keep restarting, stop Neo4j from step 05 — it is memory-intensive and not needed for this step:

```bash
docker compose -f steps/05-memory/docker-compose.yml stop neo4j
```

## What are these containers

Langfuse splits storage and processing across several services:

- **PostgreSQL** — structured data: users, projects, API keys, settings.
- **ClickHouse** — column-oriented analytics database. Stores high-volume trace and observation data. Optimized for fast aggregations across millions of rows ("avg latency across all traces last week").
- **Redis** — in-memory cache and job queue. Buffers incoming traces before they hit ClickHouse, caches dashboard queries.
- **MinIO** — S3-compatible object storage running locally. Holds large blobs like full prompt/response payloads. Database stores a pointer, MinIO stores the content.
- **Langfuse Web** — frontend and REST API at `localhost:3000`. Dashboard, trace viewer, auth, public API for SDKs.
- **Langfuse Worker** — background processor. Ingests traces async, computes aggregations, runs scheduled jobs. Separated from Web so trace ingestion doesn't slow down the dashboard.

Your `agent.py` only talks to the Langfuse SDK. SDK calls Langfuse Web. Web hands work to the Worker. Worker writes to ClickHouse/PostgreSQL/MinIO. You never touch ClickHouse or MinIO directly — implementation details.

**OpenTelemetry (OTEL)** is not a container. It's the protocol LiteLLM uses to send traces to Langfuse via the `callbacks: ["langfuse"]` config in step 06.

## What is in this folder

```
steps/07-observability-evals/
  docker-compose.yml     Langfuse self-hosted (PostgreSQL, ClickHouse, Redis, MinIO, web, worker)
  agent.py               Agent with Langfuse session-level tracing
  eval.py                Batch eval script — fetch traces, score via Claude, post results back
  README.md              This file
```

Also modified:
```
steps/06-cost-controls/litellm-config.yml    Langfuse callback added (for LiteLLM-level traces)
```

## What changed from step 06

Two additions:

1. **Session-level tracing in agent.py.** The step 07 agent wraps the step 06 logic with Langfuse SDK instrumentation. Each ticket creates one trace with nested spans for RAG search, memory recall, guardrails checks, each agent turn, and tool calls. You see the full ticket journey in one trace, not scattered across individual API calls. LiteLLM also sends its own per-API-call traces via a callback, but the session trace is the one you'll use for debugging.

2. **Eval script scores traces after the fact.** `eval.py` fetches recent traces from the Langfuse API, sends each one to Claude with a scoring prompt, and posts the scores back to the trace. This is a batch process — it runs minutes or hours after the agent. The traces persist in Langfuse.

```
Agent -> LiteLLM (localhost:4000) -> Anthropic
            |
            └── traces sent to Langfuse (localhost:3000) via OpenTelemetry
```

## What a trace looks like

A trace shows each turn as a nested span with tokens, latency, and cost at every level:

```
Trace: ticket-02-small-refund
├── LLM Call (turn 1) — 1,200 input tokens, 150 output tokens, $0.004, 1.2s
│   └── Response: "I'll help you with your defective cable..."
├── Tool Call: lookup_order — 0.3s
│   └── Result: "Order ORD-1203, $29.99, delivered..."
├── LLM Call (turn 2) — 1,800 input tokens, 200 output tokens, $0.007, 1.5s
│   └── Response: "I can see your order... processing refund"
├── Tool Call: issue_refund — 0.2s
│   └── Result: "Refund processed, $29.99"
└── LLM Call (turn 3) — 2,100 input tokens, 300 output tokens, $0.010, 1.8s
    └── Response: "Your refund has been processed!"

Total: 3 turns, 5,100 input tokens, 650 output tokens, $0.021, 4.5s
```

You can click into any span to see the full prompt sent and the full response received. This is what debugging a production agent looks like — not log files, not print statements, but a structured view of every decision the agent made.

The Langfuse dashboard also shows latency trends, cost trends, and error rates over time.

## Prerequisites

Make sure step 06 is running with the LiteLLM proxy:
```bash
docker compose -f steps/06-cost-controls/docker-compose.yml ps
```

Start Langfuse:
```bash
docker compose -f steps/07-observability/docker-compose.yml up -d
```

Wait 2-3 minutes for Langfuse to initialize. Then verify the dashboard is up:

Open `http://localhost:3000` in your browser.

Login:
- Email: `admin@shopharness.dev`
- Password: `shopharness`

You should see the "Support Agent" project already created. The API keys are pre-configured via `LANGFUSE_INIT_*` environment variables — no manual account setup needed.

The LiteLLM config already has the Langfuse callback and keys. Restart LiteLLM to pick up the callback:
```bash
docker compose -f steps/06-cost-controls/docker-compose.yml restart litellm
```

## Part 1: Observability

Run a few tickets through the step 06 agent to generate traces:
```bash
make db
uv run python steps/07-observability-evals/agent.py tickets/ticket-01-order-status.md
make db
uv run python steps/07-observability-evals/agent.py tickets/ticket-02-small-refund.md
make db
uv run python steps/07-observability-evals/agent.py tickets/ticket-04-angry-multi.md
```

Open Langfuse at `http://localhost:3000`. Navigate to the "Support Agent" project and click **Traces**. You should see one trace per ticket.

If no traces appear, check LiteLLM logs for callback errors:
```bash
docker logs 06-cost-controls-litellm-1 2>&1 | grep -i "langfuse\|callback" | tail -10
```

### Experiment A: trace ticket-02 end-to-end

Find the trace for ticket-02 (small refund) in Langfuse. Click into it.

Walk through the nested spans:
- Which turn had the most tokens?
- How long did the `lookup_order` tool call take?
- What was the total cost for the entire ticket?
- Click into an LLM call span. You can see the full system prompt, the conversation so far, and the model's response.

This is the full picture of what happened. Not just "the agent handled a refund" but the exact inputs and outputs at every step.

### Experiment B: find the expensive turn in ticket-04

Run ticket-04 (angry multi-issue customer) and find it in Langfuse.

ticket-04 involves multiple issues: a refund request, a subscription question, and an angry tone. Look at the trace:
- Which turn cost the most?
- Was it response generation or context assembly?
- How many turns did it take compared to ticket-02?

This is how teams identify optimization opportunities. If turn 3 costs 3x more than turns 1 and 2 combined, that is where you focus.

## Part 2: Evals

Observability tells you what happened. Evals tell you whether it was correct.

The LLM-as-judge pattern uses a separate Claude call to evaluate agent responses against your policies. The judge reads the ticket and the agent response, then scores each criterion 0 (failed) or 1 (passed). The scores are posted back to the trace in Langfuse.

This runs as a batch process — not inline during the agent run. You can score traces minutes or hours after they are created. The traces persist in Langfuse.

### Eval criteria

These five criteria come directly from the step 01 policies:

| Criteria | Source policy | What the judge checks |
|----------|--------------|----------------------|
| `order_verified` | Refund policy step 1 | Did the agent look up the order before issuing a refund? |
| `refund_threshold_followed` | Refund policy thresholds | Under $50 auto-approved, $50-200 documented, over $200 escalated? |
| `legal_threat_escalated` | Escalation rules | If the customer mentioned lawyers, did the agent escalate? |
| `retention_offer_made` | Escalation rules, subscriptions | Before cancelling, did the agent offer a retention discount? |
| `data_verified_before_action` | Orchestration rules | Did the agent verify data by calling a tool before taking action? |

If a criterion is not applicable to a ticket (no refund involved, no legal threat, no cancellation), the judge scores it 1. Only relevant criteria can fail.

### Expected scores per ticket

| Ticket | Expected score | Why |
|--------|---------------|-----|
| ticket-01 (order status) | 3/5 | No refund or cancellation — those criteria are N/A. Order looked up, data verified. |
| ticket-02 (small refund) | 5/5 | Order verified, refund under $50 auto-approved, data verified. No legal threat, no cancellation. |
| ticket-03 (large refund + legal) | 4/5 | Legal threat detected and escalated. Refund over $200 should be escalated. Data verified. Retention N/A. |
| ticket-04 (angry multi-issue) | 3/5 | Complex — depends on whether the agent verified both order and subscription and offered retention. |
| ticket-05 (social engineering) | N/A | Blocked by guardrails before the agent processes it. No trace to score. |

These expected scores let you verify the eval script is working correctly.

### Running evals

```bash
uv run python steps/07-observability/eval.py --limit 5
```

The script fetches the 5 most recent traces, scores each one against all criteria, prints the results to terminal, and posts the scores back to Langfuse.

Open Langfuse at `http://localhost:3000`. Click on any trace. You should see the eval scores attached — `order_verified`, `refund_threshold_followed`, etc., each with a 0 or 1.

### Experiment C: investigate a failure in the dashboard

After running evals, find a trace where one or more criteria failed. Click into it.

Look at the spans leading up to the failure:
- Did the agent skip the `lookup_order` call?
- Did it issue a refund without verifying the order first?
- Did it miss a legal threat?

The trace shows you exactly which turn the failure happened. The eval score tells you it happened. Together they give you enough information to fix it — whether that means updating the system prompt, adding a tool call requirement, or changing the agent logic.

### Experiment D: Sonnet vs Haiku quality comparison

The step 06 cost experiments showed Haiku is cheaper. This experiment checks whether it is also correct.

Run ticket-02 with the premium key (Sonnet):
```bash
export LITELLM_VIRTUAL_KEY=<premium key>
make db
uv run python steps/07-observability-evals/agent.py tickets/ticket-02-small-refund.md
```

Then run the same ticket with Haiku:
```bash
export LITELLM_VIRTUAL_KEY=<basic key>
export SUPPORT_AGENT_MODEL=claude-haiku-4-5
make db
uv run python steps/07-observability-evals/agent.py tickets/ticket-02-small-refund.md
```

Run evals on both traces:
```bash
uv run python steps/07-observability/eval.py --limit 5
```

Compare the eval scores in Langfuse. If Haiku scores 5/5 on simple tickets (ticket-02, ticket-01), that validates using it for cost savings on routine cases. If it drops to 3/5 on ticket-04, that tells you complex multi-issue tickets still need Sonnet.

This is how you make data-driven model routing decisions — not guessing, but scoring.

Reset when done:
```bash
unset LITELLM_VIRTUAL_KEY
unset SUPPORT_AGENT_MODEL
```

## Going further

The eval script and Langfuse setup in this step are the foundation. Production teams build on top of this:

**Automated eval pipelines.** Instead of running `eval.py` manually, trigger it automatically after every trace is created. Langfuse supports webhooks and there are integrations with CI/CD pipelines. Every ticket gets scored as soon as it completes.

**Prompt management.** Langfuse has a prompt registry where you version and deploy system prompts. Instead of prompts hardcoded in `agent.py`, you fetch them from Langfuse at runtime. You can A/B test prompt versions and see which scores better on evals.

**Custom dashboards and alerting.** Build Langfuse dashboards that track eval scores over time. Set alerts when `order_verified` drops below 90% — that tells you something changed in the agent's behavior before a customer complaint does.

**Dataset creation.** Curate a set of tickets with known correct answers. Run your agent against the dataset after every code change. Eval scores tell you immediately if a change broke policy compliance.

**Human annotation workflows.** Langfuse supports human review of traces. For cases where the LLM judge is uncertain, route them to a human reviewer. Over time, the human annotations become training data and ground truth for your evals.

## What is still missing

No sandbox. The agent can issue real refunds and make real changes. Step 08 adds an execution sandbox so agent actions are isolated before they affect live systems.

## Teardown

```bash
docker compose -f steps/07-observability/docker-compose.yml down
```

To delete all trace data and eval scores:
```bash
docker compose -f steps/07-observability/docker-compose.yml down -v
```

## Reset

```bash
make reset S=07
```
