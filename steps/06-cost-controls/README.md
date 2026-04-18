# 06 - Cost Controls

Up to now, every ticket uses the same model regardless of complexity. A simple "where is my order" lookup costs the same as a multi-issue cancellation with refund. This step adds a local LiteLLM proxy between the agent and your upstream API, giving you model routing, budget enforcement, and a dashboard to see where your money goes.

## What is LiteLLM

LiteLLM is an open-source proxy that sits between your agent and LLM providers. It translates between the OpenAI API format and provider-specific APIs, so your agent does not need to know which provider it is talking to. Key capabilities:

- **Model routing** — one proxy, many models. Your code calls `claude-sonnet-4-20250514` or `claude-haiku-4-5` and LiteLLM routes the request to the right endpoint.
- **Budget enforcement** — set spend limits per key, per team, or per virtual key. Requests that would exceed the limit are rejected before they reach the provider.
- **Cost tracking** — LiteLLM logs every request with model, tokens, and cost. The dashboard at `localhost:4000/ui` shows spend by model over time.

Configuration is a single YAML file (`litellm-config.yml`). No code changes needed to add a model or adjust a budget.

## What is in this folder

```
steps/06-cost-controls/
  agent.py               Agent with LiteLLM proxy, configurable model, cost stats
  docker-compose.yml     LiteLLM container
  litellm-config.yml     Model list with Sonnet and Haiku configured
  empty-settings.json    Prevents Claude Code from loading global settings
  README.md              This file
```

The agent reuses the MCP server from step 02, policies from step 01, orchestration rules from step 03, guardrails from step 04, RAG and memory from step 05. No files were copied.

## What changed from step 05

**LiteLLM proxy in request path.** The agent sets `ANTHROPIC_BASE_URL` to `http://localhost:4000` and `ANTHROPIC_API_KEY` to the LiteLLM master key. Every API call now goes through LiteLLM before reaching your upstream provider.

**Configurable model.** A `MODEL` constant at the top of `agent.py` controls which model handles the ticket. Change it from `claude-sonnet-4-20250514` to `claude-haiku-4-5` without touching any other code.

**Cost stats per ticket.** After each ticket, the agent prints `[stats] Cost: $X.XXXX` from `final_result.total_cost_usd`. You can see this per-ticket cost alongside the LiteLLM dashboard view.

**Proxy compatibility adjustments.** The agent disables thinking (`thinking={"type": "disabled"}`) and sets `effort=None`. The upstream proxy routes through AWS Bedrock, which does not support those parameters. More on this in the "Proxy compatibility" section below.

## Prerequisites

Start the LiteLLM proxy and its PostgreSQL database (for the dashboard):

```bash
docker compose -f steps/06-cost-controls/docker-compose.yml up -d
```

Verify it is healthy:

```bash
docker compose -f steps/06-cost-controls/docker-compose.yml ps
```

Wait for the status to show `healthy`. LiteLLM takes about 10-15 seconds to start. You can also check directly:

```bash
curl http://localhost:4000/health -H "Authorization: Bearer sk-shopharness-workshop"
```

You also need the pgvector and Mem0 containers from step 05 running (for RAG and memory):

```bash
docker compose -f steps/05-memory/docker-compose.yml up -d
```

If you have not already embedded the knowledge base:

```bash
uv run python steps/05-memory/embed_kb.py
```

## Run it

```bash
uv run python steps/06-cost-controls/agent.py tickets/ticket-01-order-status.md
uv run python steps/06-cost-controls/agent.py tickets/ticket-02-small-refund.md
```

Watch the output for:
- `[cost] Model: claude-sonnet-4-20250514` — confirms which model is being used
- `[cost] LiteLLM proxy: http://localhost:4000` — confirms requests route through LiteLLM
- `[stats] Cost: $X.XXXX` — per-ticket cost from the Agent SDK

## LiteLLM dashboard

Open `http://localhost:4000/ui` in your browser.

Login credentials:
- **Username:** `admin`
- **Password:** `sk-shopharness-workshop` (the master key from litellm-config.yml)

What to look for:

- **Request logs** — every request with model name, input tokens, output tokens, and cost. Requests from step 06 appear here in real time.
- **Spend by model** — Sonnet requests cost more than Haiku. After running the model routing experiment, you can see the difference visually.
- **Total spend** — running total across all requests through this LiteLLM instance.

Dashboard data is stored in the LiteLLM PostgreSQL database (port 5435). It persists across container restarts. To reset, run `docker compose -f steps/06-cost-controls/docker-compose.yml down -v`.

## Real-world cost scenarios for a support agent

### Ticket triage routing

Most support tickets are simple. "Where is my order?" is a lookup. "Why was I charged twice?" is a refund check. These do not need the most capable model — they need a fast, cheap model that can read a ticket and call a tool.

Routing simple tickets to Haiku and complex multi-issue tickets to Sonnet cuts 60-80% of model costs on typical support queues. The classification itself is cheap — a small model or a keyword heuristic can sort tickets into simple and complex buckets before the main agent runs.

In `litellm-config.yml`, both models are already configured. The routing decision lives in your code (the `MODEL` constant, or dynamic selection logic you add).

### Budget per customer tier

Premium customers expect faster, higher-quality responses. Free-tier customers expect correct answers. LiteLLM virtual keys let you assign different budgets and model access per team, per customer tier, or per use case.

Example: create a `sk-premium` virtual key with access to Sonnet and a `sk-free` virtual key with access to Haiku only. Your application selects the key based on the customer's subscription level. LiteLLM enforces the model restriction — a request from `sk-free` trying to use Sonnet is rejected at the proxy.

### Circuit breaker on runaway tickets

A complex ticket with 15 tool calls — checking order status, processing a refund, looking up warranty, escalating to a human — can cost $2 or more per ticket. Without a spending limit, a spike of 50 complex tickets costs $100 before anyone notices.

`max_budget_usd` in `ClaudeAgentOptions` acts as a circuit breaker. When the agent hits the limit mid-conversation, it stops rather than continuing to spend. The experiment below shows this in action.

### Cost visibility driving optimization

The LiteLLM dashboard shows which tickets cost the most. In a real support queue, 90% of cost comes from 10% of tickets. Those are the tickets worth optimizing — tighter tool call limits, better RAG so fewer context tokens are loaded, or a cheaper model for the initial triage pass.

Without visibility, you are guessing. With the dashboard, you can see the expensive tickets, look at the traces, and find the specific turns driving cost.

## Experiments

### A. Model routing via config (no code changes)

**Goal:** Switch the backing model from Sonnet to Haiku without touching agent code. This is how infra teams control AI spend in production.

1. Run a simple ticket with the default config (Sonnet):
   ```bash
   make db
   uv run python steps/06-cost-controls/agent.py tickets/ticket-01-order-status.md
   ```
   Note the cost in `[stats] Cost:`.

2. Open `steps/06-cost-controls/litellm-config.yml`. Find the primary model entry:
   ```yaml
   - model_name: claude-sonnet-4-20250514
     litellm_params:
       model: anthropic/claude-sonnet-4-20250514   # <-- change this line
   ```
   Change `anthropic/claude-sonnet-4-20250514` to `anthropic/claude-haiku-4-5`.

3. Restart LiteLLM to pick up the new config:
   ```bash
   docker compose -f steps/06-cost-controls/docker-compose.yml restart litellm
   sleep 15
   ```

4. Run the same ticket again. No code changes — same agent, same model ID in code:
   ```bash
   make db
   uv run python steps/06-cost-controls/agent.py tickets/ticket-01-order-status.md
   ```
   The cost should drop by ~66%. The agent still asks for `claude-sonnet-4-20250514` but LiteLLM routes it to Haiku.

5. Open `http://localhost:4000/ui`. Both requests appear in the log. Same agent, different backing models, different costs.

**This is the production pattern.** The agent code never changes. The infra team controls which model backs each request through YAML config. Monday it is Sonnet. The bill comes in Tuesday, they switch to Haiku. No deploy, no PR, no code review.

Revert the config change when done (change back to `anthropic/claude-sonnet-4-20250514`) and restart LiteLLM.

### B. Budget limit

**Goal:** Watch the circuit breaker stop a runaway agent mid-conversation.

1. In `steps/06-cost-controls/agent.py`, find the `ClaudeAgentOptions` block and add a budget limit:
   ```python
   options = ClaudeAgentOptions(
       ...
       max_budget_usd=0.01,  # Add this line
       ...
   )
   ```

2. Run a complex multi-issue ticket:
   ```bash
   uv run python steps/06-cost-controls/agent.py tickets/ticket-04-angry-multi.md
   ```

3. Watch the agent hit the budget limit mid-conversation. The SDK raises a budget exception rather than continuing to spend.

This is the circuit breaker pattern. In production, you catch the exception, log the incident, and route the ticket to a human agent rather than letting costs spiral.

Remove the `max_budget_usd` line when you are done with this experiment.

## Proxy compatibility (real-world lesson)

Your agent's capabilities are constrained by what your API gateway supports.

Our upstream proxy routes through AWS Bedrock, which does not support the `effort` parameter or adaptive thinking. If you set `thinking={"type": "enabled"}` or pass `effort="high"`, the request fails at the proxy — not at the Anthropic API, but at your company's gateway.

We configured the agent to match this constraint:
- `thinking={"type": "disabled"}` — thinking is off
- `effort=None` — effort parameter is not passed
- Explicit model IDs (`claude-sonnet-4-20250514`, `claude-haiku-4-5`) rather than aliases

This is a real pattern. In production, you discover these constraints when requests fail in staging. You then adjust your agent config to match what your infrastructure actually supports, not what the API documentation says is possible. The `strict-mcp-config` flag serves a similar purpose — it prevents Claude Code from loading remote MCP tools from the user's global config, so the agent only has access to the tools you explicitly configured.

When you build agents, always test against your actual API gateway, not the provider's API directly.

## Going further

**Complexity router.** LiteLLM supports routing based on request complexity. You can configure it to automatically send short, simple prompts to Haiku and long or complex prompts to Sonnet, without changing your application code.

**Confidence-based routing.** Call a cheap model first. If its response meets a confidence threshold (or passes a validation check), return it. If not, escalate to Sonnet. Saves money on the easy cases while maintaining quality on hard ones.

**Fallback chains.** Configure LiteLLM to fall back to a secondary model if the primary is unavailable or rate-limited. Improves resilience without code changes in your agent.

**Virtual keys for per-team budget tracking.** Create a virtual key per team or product line. LiteLLM tracks spend per key. You can see which team is spending what without changing your agents — they just use their assigned key.

**Response caching.** LiteLLM can cache responses to identical requests. For a support agent, exact cache hits are rare, but semantic caching (similar questions get the same answer) can reduce cost on repetitive ticket types.

**Effort parameter for cost/quality tradeoffs.** When using the Anthropic API directly (not through a proxy that blocks it), `effort` lets you trade response quality for cost. `effort="low"` is faster and cheaper, `effort="high"` produces more thorough responses. Worth exploring once your infrastructure supports it.

**LiteLLM Enterprise.** The open-source version covers model routing and budget enforcement. The Enterprise version adds SSO, RBAC, audit logs, and governance controls for organizations that need to manage access and compliance across teams.

## What is still missing

- **No observability** — you can see total cost per ticket, but you cannot trace individual turns, see which tool calls took longest, or debug a failure without reading log output. Step 07 adds Langfuse for turn-level observability.
- **No sandbox** — the agent runs tools against a live (test) database. Step 08 adds a sandbox so tool calls are isolated.

## Teardown

Stop the LiteLLM container:

```bash
docker compose -f steps/06-cost-controls/docker-compose.yml down
```

Stop the step 05 containers (if no longer needed):

```bash
docker compose -f steps/05-memory/docker-compose.yml down
```

To also delete memory and embedding data:

```bash
docker compose -f steps/05-memory/docker-compose.yml down -v
```

## Reset

```bash
make reset S=06
make db
```
