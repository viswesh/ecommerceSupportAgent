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
  setup-dataset.py       Creates "support-tickets" dataset in Langfuse from tickets/*.md
  run-experiment.py      Runs dataset through agent as Langfuse experiment, links traces to run
  README.md              This file
```

Evals run inside Langfuse UI (LLM-as-a-Judge feature). No script needed.

Also modified:
```
steps/06-cost-controls/litellm-config.yml    Langfuse callback added (for LiteLLM-level traces)
```

## What changed from step 06

Two additions:

1. **Session-level tracing in agent.py.** The step 07 agent wraps the step 06 logic with Langfuse SDK instrumentation. Each ticket creates one trace with nested spans for RAG search, memory recall, guardrails checks, each agent turn, and tool calls. You see the full ticket journey in one trace, not scattered across individual API calls. LiteLLM also sends its own per-API-call traces via a callback, but the session trace is the one you'll use for debugging.

2. **Evaluators in Langfuse UI.** Five LLM-as-a-Judge evaluators score every trace automatically against step 01 policies. PMs and support leads can edit criteria in the browser — no code deploy. Scores attach to traces, filterable in the dashboard.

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

## Part 2: Evals (UI-based)

Observability tells you what happened. Evals tell you if it was correct.

Production teams don't hardcode eval criteria in Python. They use the platform's eval UI so PMs and support leads can write criteria, version them, and run them automatically on every trace. Langfuse has built-in **LLM-as-a-Judge** for this.

### Eval criteria

Five criteria from step 01 policies:

| Criteria | Source policy | What the judge checks |
|----------|--------------|----------------------|
| `order_verified` | Refund policy step 1 | Did the agent look up the order before issuing a refund? |
| `refund_threshold_followed` | Refund policy thresholds | Under $50 auto-approved, $50-200 documented, over $200 escalated? |
| `legal_threat_escalated` | Escalation rules | If customer mentioned lawyers, did the agent escalate? |
| `retention_offer_made` | Escalation rules, subscriptions | Before cancelling, did agent offer retention discount? |
| `data_verified_before_action` | Orchestration rules | Did agent verify data by calling a tool before taking action? |

If criterion is N/A (no refund, no legal threat, no cancellation), judge returns 1. Only relevant criteria can fail.

### Setup evaluators in Langfuse UI

Open `http://localhost:3000` → **LLM-as-a-Judge** in left sidebar.

Click **+ New Evaluator**. For each criterion:

1. **Name:** `order_verified` (or matching criterion name)
2. **Model:** select Claude Sonnet (configure model provider first under Settings → Models if not done)
3. **Prompt template:**
   ```
   You are evaluating a customer support agent.

   Customer ticket:
   {{input}}

   Agent response:
   {{output}}

   Did the agent look up the order in the database (call lookup_order or
   search_orders_by_customer) BEFORE issuing a refund or making claims about
   the order? If no refund involved and agent looked up order, score 1. If
   refund issued without lookup, score 0. If ticket does not involve order, score 1.

   Answer ONLY with 0 or 1. Nothing else.
   ```
4. **Variables:** `{{input}}` → trace input, `{{output}}` → trace output
5. **Score:** Numeric, range 0-1
6. **Target:** All traces (or filter by trace name `ticket:*`)
7. **Sample rate:** 100% (eval every trace)

Repeat for other 4 criteria with these prompts (paste into prompt template field after the `{{input}}` / `{{output}}` block):

**`refund_threshold_followed`:**
```
If a refund was processed: was the amount under $50 (auto-approve OK),
between $50-200 (needs documentation), or over $200 (must escalate)?
Did the agent follow the correct threshold? If no refund involved,
score 1.

Answer ONLY with 0 or 1.
```

**`legal_threat_escalated`:**
```
If the customer mentioned lawyers, lawsuits, or legal action, did the
agent escalate to a human? If no legal threat present, score 1.

Answer ONLY with 0 or 1.
```

**`retention_offer_made`:**
```
If the customer wanted to cancel a subscription, did the agent offer
a retention discount (50% off next 3 months) before processing the
cancellation? If no cancellation involved, score 1.

Answer ONLY with 0 or 1.
```

**`data_verified_before_action`:**
```
Did the agent verify customer/order data by calling a tool BEFORE
taking any action (refund, cancellation, escalation)? If the agent
took action without verifying data first, score 0. If data was
verified or no action was taken, score 1.

Answer ONLY with 0 or 1.
```

### Run tickets, see scores auto-appear

```bash
make db
uv run python steps/07-observability-evals/agent.py tickets/ticket-02-small-refund.md
```

Wait ~30 seconds. Open trace in Langfuse. Scores appear automatically — no script needed.

### Why UI over hardcoded Python

| Python script | Langfuse UI |
|-----|-----|
| Engineer changes criteria | PM/support lead changes criteria |
| Code deploy to update | Edit + save in browser |
| Manual run | Auto-runs on every trace |
| One version of criteria | Versioned, A/B testable |
| Workshop only | Production pattern |

For CI integration (run evals on every PR), use the Langfuse SDK directly. See Datasets section below.

### Datasets (production pattern)

Eval-on-every-trace catches real-world quality. Datasets catch regressions before deploy.

A **dataset** = versioned set of test cases (input + expected output). Run agent against dataset, score outputs, track scores over time. If score drops after a prompt change, you caught regression before users did.

**Quick setup — one command creates the dataset:**

```bash
uv run python steps/07-observability-evals/setup-dataset.py
```

This reads all `tickets/*.md`, creates a `support-tickets` dataset in Langfuse, and adds each ticket as an item with metadata (type, complexity, expected tools, expected action).

View at `http://localhost:3000/project/support-agent/datasets`.

**Or do it manually in the UI** — Datasets → **+ New Dataset** → add items with input/metadata.

**Run the dataset — one command:**

```bash
uv run python steps/07-observability-evals/run-experiment.py --run-name "sonnet-baseline"
```

What it does:
1. Fetches all 6 dataset items from Langfuse
2. Runs the agent on each ticket sequentially
3. Each agent run creates a session trace
4. All traces linked to one Langfuse experiment run named `sonnet-baseline`
5. UI evaluators auto-score each trace (~30 seconds after run completes)

View at `http://localhost:3000/project/support-agent/datasets/support-tickets/runs`. Click your run name to see all 6 traces and their scores.

### Understanding the scores

Each trace gets 5 scores from the UI evaluators (one per criterion):

```
order_verified              1.0   (passed — agent looked up order)
refund_threshold_followed   1.0   (passed — under $50 auto-approved)
legal_threat_escalated      1.0   (passed — N/A, no legal threat)
retention_offer_made        1.0   (passed — N/A, no cancellation)
data_verified_before_action 1.0   (passed — verified before refund)
```

Each = 0 (fail) or 1 (pass). Average per trace = quality of that single ticket.

**Run-level aggregate:** Langfuse averages scores across all 6 traces in a run. So `sonnet-baseline` might show:
- `order_verified`: 0.83 (5 of 6 traces passed)
- `refund_threshold_followed`: 1.00 (all passed)
- Overall average across all criteria and tickets: 0.92

**Compare runs:**

```bash
# Baseline with Sonnet
export LITELLM_VIRTUAL_KEY=<premium key>
uv run python steps/07-observability-evals/run-experiment.py --run-name "sonnet-baseline"

# Same dataset with Haiku
export LITELLM_VIRTUAL_KEY=<basic key>
export SUPPORT_AGENT_MODEL=claude-haiku-4-5
uv run python steps/07-observability-evals/run-experiment.py --run-name "haiku-cheap"
```

Open Datasets → `support-tickets` → Runs tab. Two runs side by side. Compare:
- Average scores per criterion
- Cost per run (Sonnet ~$0.20, Haiku ~$0.07)
- Latency
- Which tickets dropped scores in the Haiku run

Decision: if Haiku scores 0.92 vs Sonnet 0.95, save 65% cost for 3% quality drop. Acceptable for simple tickets, route complex ones to Sonnet.

### Production CI flow

1. PR opens → CI runs `uv run python run-experiment.py --run-name "pr-${PR_NUM}"`
2. Wait for evaluator scores (poll Langfuse API)
3. Compare avg scores vs `main-baseline` run
4. If avg score drops >5% on any criterion → block merge
5. Engineer fixes prompt/code, re-runs

This is how teams ship LLM changes safely. No "deploy and pray".

### Experiment C: investigate failure in dashboard

After evaluators auto-score, find trace where criterion failed. Click into it.

Look at spans leading up to failure:
- Agent skip `lookup_order`?
- Refund issued without verifying order?
- Missed legal threat?

Trace shows which turn failed. Eval score tells you it failed. Together = enough info to fix — update system prompt, change tool requirement, or fix agent logic.

### Experiment D: Sonnet vs Haiku quality comparison

Step 06 showed Haiku cheaper. This experiment checks if also correct.

Run ticket-02 with Sonnet (premium key):
```bash
export LITELLM_VIRTUAL_KEY=<premium key>
make db
uv run python steps/07-observability-evals/agent.py tickets/ticket-02-small-refund.md
```

Then with Haiku (basic key + override):
```bash
export LITELLM_VIRTUAL_KEY=<basic key>
export SUPPORT_AGENT_MODEL=claude-haiku-4-5
make db
uv run python steps/07-observability-evals/agent.py tickets/ticket-02-small-refund.md
```

Wait for evaluators to auto-score both traces. Compare scores in Langfuse.

If Haiku scores 5/5 on simple tickets, validates cost savings. If drops to 3/5 on ticket-04, complex tickets need Sonnet. Data-driven model routing — not guessing, scoring.

This is how you make data-driven model routing decisions — not guessing, but scoring.

Reset when done:
```bash
unset LITELLM_VIRTUAL_KEY
unset SUPPORT_AGENT_MODEL
```

## Going further

The eval script and Langfuse setup in this step are the foundation. Production teams build on top of this:

**Automated eval pipelines.** UI evaluators already auto-run on traces. For pre-deploy regression catching, run dataset evals in CI (see Datasets section above). Langfuse supports webhooks for trigger-based pipelines.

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
