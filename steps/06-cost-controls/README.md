# 06 - Cost Controls

Up to now, every ticket uses the same model and there is no spending limit. Anyone with the API key can call any model as much as they want. In a real company with multiple teams building on LLMs, this is how you end up with a surprise bill and no idea who spent what.

## What is LiteLLM

LiteLLM is an open-source API gateway that sits between your applications and LLM providers. Developers send requests to LiteLLM instead of directly to Anthropic or OpenAI. LiteLLM:

- **Unified API** — developers write OpenAI-format code. LiteLLM translates the full request (messages, tools, system prompt) to whatever the provider expects (Anthropic, Bedrock, Azure) and translates the response back. Your code works the same regardless of which provider handles the request.
- **Virtual keys** — each team gets their own API key with a budget limit, rate limit, and list of allowed models. No one shares the raw provider key.
- **Spend tracking** — every call is logged with team, user, model, tokens, and cost. The dashboard shows who is spending what.
- **Budget enforcement** — when a team hits their budget, requests are rejected. No surprise bills.
- **Fallback routing** — if one provider is down, route to another automatically

Developers choose which model to call. LiteLLM does not secretly swap models. It enforces access controls and tracks costs.

## What is in this folder

```
steps/06-cost-controls/
  docker-compose.yml      LiteLLM proxy + PostgreSQL for dashboard
  litellm-config.yml      Model definitions and gateway settings
  setup-keys.sh           Script to create virtual keys for experiments
  agent.py                Agent routing through LiteLLM
  README.md               This file
```

## What changed from step 05

1. **LiteLLM proxy** in the request path. The agent sends requests to `localhost:4000` (LiteLLM) instead of directly to the upstream API. LiteLLM forwards to the upstream and tracks everything.

2. **Virtual keys.** Instead of using the raw API key, the agent uses a virtual key created by LiteLLM. Each key has a budget, rate limit, and allowed models.

3. **Dashboard.** Open `localhost:4000/ui` to see spend per key, per model, in real time.

## How enterprises use LiteLLM

In a real company, the setup looks like this:

```
Organization (ShopHarness)
├── Premium Support Team
│   ├── Budget: $5,000/month
│   ├── Allowed models: Sonnet, Haiku
│   └── Virtual keys: one per developer + one service account for production
├── Basic Support Team
│   ├── Budget: $500/month
│   ├── Allowed models: Haiku only
│   └── Virtual keys: one service account
└── Internal Tools Team
    ├── Budget: $2,000/month
    ├── Allowed models: Sonnet, Haiku, Opus
    └── Virtual keys: one per developer
```

Developers choose which model to call in their code. The virtual key controls what they are allowed to use and how much they can spend. The infra team creates keys and sets limits. The dashboard shows who is spending what.

## Prerequisites

Make sure step 05 containers are running (pgvector for RAG and memory):
```bash
docker compose -f steps/05-memory/docker-compose.yml ps
```

Start the LiteLLM proxy and its database:
```bash
docker compose -f steps/06-cost-controls/docker-compose.yml up -d
sleep 15
docker compose -f steps/06-cost-controls/docker-compose.yml ps
```

Verify LiteLLM is healthy:
```bash
curl http://localhost:4000/health -H "Authorization: Bearer sk-shopharness-workshop"
```

Create virtual keys for the experiments. You can do this via the script or the UI:

**Option 1: Script**
```bash
bash steps/06-cost-controls/setup-keys.sh
```

**Option 2: Dashboard UI**

Open `http://localhost:4000/ui` in your browser.

Login:
- **Username:** `admin`
- **Password:** `sk-shopharness-workshop`

1. Open `http://localhost:4000/ui` and log in (admin / sk-shopharness-workshop)
2. Go to **Teams** and create two teams:
   - Premium Support: team_id `premium-support`, budget $1.00/day, models `claude-sonnet-4-20250514`, `claude-haiku-4-5`
   - Basic Support: team_id `basic-support`, budget $0.10/day, models `claude-haiku-4-5`
3. Go to **Virtual Keys** and click **Create Key**
4. Create a key for the premium team:
   - Key Name: `shopharness-premium-agent`
   - Team: select `Premium Support`
   - Leave Models empty — the key inherits allowed models from the team
5. Create a key for the basic team:
   - Key Name: `shopharness-basic-agent`
   - Team: select `Basic Support`
   - Leave Models empty

Either way, you get two keys:
- **Premium support** — $1.00/day budget, Sonnet + Haiku access
- **Basic support** — $0.10/day budget, Haiku only

Save the keys. You will use them in the experiments.

## LiteLLM dashboard

What to look for:
- **Request logs** — every request with the virtual key, model, tokens, and cost
- **Spend by key/team** — see which team is spending the most
- **Budget status** — how close each key is to its limit

## Run it

With the default key (master key, no budget limit):
```bash
make db
uv run python steps/06-cost-controls/agent.py tickets/ticket-01-order-status.md
```

With a virtual key (budget enforced):
```bash
make db
export LITELLM_VIRTUAL_KEY=<paste premium key from setup-keys.sh>
uv run python steps/06-cost-controls/agent.py tickets/ticket-01-order-status.md
```

## Experiments

### A. Virtual keys with budgets

**Goal:** See budget enforcement in action. Two teams, different budgets, same agent.

1. Export the premium support key:
   ```bash
   export LITELLM_VIRTUAL_KEY=<premium key from setup-keys.sh>
   ```

2. Run a few tickets:
   ```bash
   make db
   uv run python steps/06-cost-controls/agent.py tickets/ticket-01-order-status.md
   uv run python steps/06-cost-controls/agent.py tickets/ticket-02-small-refund.md
   ```
   These should work — the premium team has a $1.00 budget.

3. Now export the basic support key:
   ```bash
   export LITELLM_VIRTUAL_KEY=<basic key from setup-keys.sh>
   ```

4. Run a ticket:
   ```bash
   make db
   uv run python steps/06-cost-controls/agent.py tickets/ticket-01-order-status.md
   ```
   This should work initially. Run a few more tickets and the $0.10 budget will be hit. The proxy rejects the request.

5. Open the dashboard at `localhost:4000/ui`. You can see spend tracked separately for each key.

### B. Model access controls

**Goal:** See what happens when a key tries to use a model it is not allowed to.

1. Export the basic support key (Haiku only):
   ```bash
   export LITELLM_VIRTUAL_KEY=<basic key from setup-keys.sh>
   ```

2. The agent is configured to use `claude-sonnet-4-20250514`. Run a ticket:
   ```bash
   make db
   uv run python steps/06-cost-controls/agent.py tickets/ticket-01-order-status.md
   ```
   The proxy should reject the request — the basic key only allows Haiku, not Sonnet.

3. This is how teams control costs per key. The basic support team cannot accidentally use the expensive model even if the code asks for it.

### C. Spend tracking in the dashboard

**Goal:** See cost breakdown across teams and models.

1. Run several tickets with the premium key, then several with the basic key (using allowed models).

2. Open the dashboard. Look at:
   - Total spend per team
   - Which model each team used
   - Token counts per request
   - Cost per request

   This is the visibility that lets you answer "who is spending what" without digging through logs.

## Real-world cost scenarios for a support agent

**Ticket triage routing.** Most support tickets are simple lookups ("where is my order?"). These can be handled by Haiku at 1/3 the cost of Sonnet. Create two agent deployments — one using Haiku for triage, one using Sonnet for complex tickets. Each gets its own virtual key with its own budget. The triage agent handles 80% of volume at low cost.

**Budget per customer tier.** Premium customers get the Sonnet-powered agent. Free tier customers get the Haiku-powered agent. Different virtual keys, different budgets, same agent code.

**Circuit breaker.** Add `max_budget_usd=0.50` to the Agent SDK options in agent.py. A complex ticket with 15 tool calls that would cost $2+ gets stopped mid-conversation. The agent escalates to a human instead of continuing to spend.

**Cost visibility driving optimization.** The dashboard shows that 90% of cost comes from 10% of tickets. You investigate those tickets and find they are retrying failed tool calls. You fix the tool, cost drops.

## Proxy compatibility (real-world lesson)

Your agent's capabilities are constrained by what your API gateway supports. Our upstream proxy routes through AWS Bedrock, which does not support the effort parameter or adaptive thinking. The agent is configured to match: thinking is disabled, explicit model IDs are used.

In production, you match your agent config to your infrastructure. This is normal — not every feature is available through every provider path.

## Going further

- **Fallback chains** — if one provider is down, route to another. LiteLLM handles this in config.
- **Rate limiting** — set requests-per-minute per key. Prevents runaway scripts.
- **Model-specific budgets per key** — $10/day for Sonnet, $50/day for Haiku on the same key.
- **Virtual keys per environment** — separate keys for dev, staging, production.
- **LiteLLM Enterprise** — SSO, RBAC, audit logs, org-level hierarchy for larger companies.

## What is still missing

- **No observability** — you can see cost in the dashboard but cannot trace individual turns or debug why the agent made a specific decision. Step 07 adds observability via Langfuse.
- **No sandbox.**

## Teardown

```bash
docker compose -f steps/06-cost-controls/docker-compose.yml down
```

To delete dashboard data:
```bash
docker compose -f steps/06-cost-controls/docker-compose.yml down -v
```

## Reset

```bash
make reset S=06
make db
unset LITELLM_VIRTUAL_KEY
```
