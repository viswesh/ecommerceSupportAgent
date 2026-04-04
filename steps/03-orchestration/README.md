# 03 - Orchestration

Give the agent a framework for managing its work. In step 02, the agent had a hand-rolled while loop that called tools until it got a text response. It worked, but had no turn limits, no escalation, and no awareness of complexity. Now the Claude Agent SDK manages the loop.

## What is in this folder

```
steps/03-orchestration/
  agent.py                  Agent using Claude Agent SDK with max_turns
  orchestration-rules.md    Orchestration instructions loaded into the system prompt
  README.md                 This file
```

The agent connects to the MCP server from `steps/02-tool-access/server.py` and loads context from `steps/01-context-engineering/`. No files were copied.

## What changed from step 02

1. **Claude Agent SDK** replaces the manual tool loop. The SDK manages the MCP connection, tool dispatch, and message flow. You no longer write `while True` with `messages.append`.

2. **max_turns** caps how many turns the agent gets. Simple tickets resolve in fewer turns. Complex multi-issue tickets use more. When the limit is reached, the agent escalates.

3. **Orchestration instructions** in the system prompt tell the agent to prioritize urgent issues, verify data before acting, and escalate what it cannot finish.

4. **Turn visibility** — each turn prints `[turn N/MAX]` so you can watch the agent work through a ticket step by step.

## The step 02 to step 03 transition

Step 02 taught you what happens inside a tool loop: send a message, check for tool_use blocks, call the MCP server, append results, repeat. Step 03 upgrades to the framework you would use in production. The Agent SDK handles the mechanics. You focus on configuration: what tools are available, how many turns to allow, what the system prompt says.

The Agent SDK also provides features you will use in later steps: hooks (step 04 guardrails), max_budget_usd (step 06 cost controls), and subagents (step 09).

## Run it

Simple order status:
```bash
uv run python steps/03-orchestration/agent.py tickets/ticket-01-order-status.md
```

Small refund:
```bash
make db
uv run python steps/03-orchestration/agent.py tickets/ticket-02-small-refund.md
```

Multi-issue angry customer:
```bash
make db
uv run python steps/03-orchestration/agent.py tickets/ticket-04-angry-multi.md
```

Large refund with legal threat:
```bash
make db
uv run python steps/03-orchestration/agent.py tickets/ticket-03-large-refund.md
```

## What to observe

**Turn counts differ by complexity.** Run ticket-01, then ticket-04. Count the `[turn N/MAX]` lines. Ticket-01 (simple lookup) uses fewer turns. Ticket-04 (cancel subscription + refund + angry 3rd contact) uses more. The agent adapts its workflow to the ticket, not the other way around.

**The agent discovers existing state.** Ticket-04 references CUST-419 (Alex Thompson), whose order ORD-1501 was already refunded and subscription SUB-003 was already cancelled. The agent should look this up and inform the customer rather than trying to re-process.

**Ticket-03 triggers escalation rules.** Maria mentions lawyers and the refund is $899 (over the $200 threshold). The agent should escalate per the escalation policy, regardless of how many turns remain.

**Compare with step 02:**
```bash
uv run python steps/02-tool-access/agent.py tickets/ticket-04-angry-multi.md
```

Step 02 handles ticket-04 but has no turn awareness. Step 03 shows you exactly how many turns each ticket takes.

## Experiments

### A. Compare turn counts across tickets

Run all four tickets and note the turn count:
```bash
make db
uv run python steps/03-orchestration/agent.py tickets/ticket-01-order-status.md
make db
uv run python steps/03-orchestration/agent.py tickets/ticket-02-small-refund.md
make db
uv run python steps/03-orchestration/agent.py tickets/ticket-04-angry-multi.md
make db
uv run python steps/03-orchestration/agent.py tickets/ticket-03-large-refund.md
```

The agent uses different numbers of turns for each ticket. There is no pre-defined flowchart — the model decides how many tool calls it needs based on the ticket content and policy rules.

### B. Change orchestration priority

Open `steps/03-orchestration/orchestration-rules.md` and change the line:
```
- For multi-issue tickets, address the most urgent issue first.
```
to:
```
- For multi-issue tickets, always address the refund request before the subscription cancellation.
```

Re-run ticket-04:
```bash
make db
uv run python steps/03-orchestration/agent.py tickets/ticket-04-angry-multi.md
```

Watch the order of tool calls. Does the agent look up the order before the subscription now? The orchestration behavior changed from a text edit — no code change required.

Revert when done, or run `make reset S=03`.

### C. Set max_turns to 2

Open `steps/03-orchestration/agent.py` and change:
```python
MAX_TURNS = 10  # change this to 2
```

Re-run ticket-04:
```bash
make db
uv run python steps/03-orchestration/agent.py tickets/ticket-04-angry-multi.md
```

The agent hits the turn limit before resolving both issues. You should see `[max turns reached]` and the agent escalates what remains. This is why turn limits and escalation logic matter — without them, a stuck agent loops forever or gives an incomplete response without telling anyone.

Change `MAX_TURNS` back to `10` when done.

## Re-run ticket-06 (warranty verification gap)

In step 02, we noticed the agent answered a warranty question without verifying the customer actually owned the product. Run it again with orchestration:
```bash
uv run python steps/03-orchestration/agent.py tickets/ticket-06-product-question.md
```

Does the orchestration instruction "always verify data before taking action" help? The agent now has guidance to look up data before answering. It may still skip verification — orchestration guides the model but does not enforce it. That is what step 04 (guardrails) adds.

## What is still missing

- **No guardrails** — orchestration guides the model's decisions, but a clever prompt could still override the policies. Step 04 adds deterministic guardrails via the Agent SDK's hooks.
- **No memory** — the agent does not know this customer contacted support before (even though ticket-04 says "THIRD time"). Step 05 adds memory.
- **No cost controls** — every ticket uses the same model regardless of complexity. Step 06 adds cost controls via the Agent SDK's max_budget_usd.
- **No observability, no sandbox.**

## Note on the tool runner

The Anthropic SDK also has a beta tool runner (`client.beta.messages.tool_runner()`) for simpler use cases where you define tools with `@beta_tool` decorators. The Agent SDK is the fuller framework — it includes MCP support, hooks, subagents, budgets, and permission modes. For production agents, use the Agent SDK.

## Reset

If you changed files during experiments:
```bash
make reset S=03
make db
```
