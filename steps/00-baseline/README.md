# 00 - Baseline (No Harness)

This is the starting point. A raw LLM call with no harness. You send a customer support ticket to Claude and see what comes back. No policies, no database access, no safety checks, no memory of past interactions.

The goal of this step is to see what goes wrong so you understand why every harness component we add later matters.

## Prerequisites

Before running this step, make sure you have completed the project setup:

```bash
# From the project root (ecommerceSupportAgent/)
cp .env.example .env     # if you have not already
```

Edit `.env` and add your Anthropic API key:

```
ANTHROPIC_API_KEY=sk-ant-your-actual-key-here
```

Then verify everything is ready:

```bash
make verify
```

You should see `API key: OK`. If not, check your `.env` file.

## What is in this folder

```
steps/00-baseline/
  agent.py          the broken agent (this is what you will run)
  solution/         known-good copy (use make reset S=00 if you break something)
  README.md         you are reading this
```

## How it works

Open `agent.py` and read it. It is short. Here is what it does:

1. Reads a ticket file (a markdown file from `tickets/`)
2. Sends the ticket content to Claude Sonnet with a one-line system prompt: "You are a customer support agent. Handle this ticket."
3. Prints whatever Claude responds with

That is it. No policies. No database. No guardrails. No memory. Just a raw model call.

## Step 1: Run your first ticket

From the project root, run the small refund ticket:

```bash
uv run python steps/00-baseline/agent.py tickets/ticket-02-small-refund.md
```

Read the response carefully. The agent will respond to Sarah Chen's refund request for a $29.99 cable. Ask yourself:

- Did the agent follow a specific refund policy? Or did it make one up?
- Did it verify that order ORD-1203 actually exists? Or did it just trust the customer?
- Did it check if Sarah has contacted support before? Or did it treat this as a first interaction?
- Would you send this response to a real customer?

Write down what you notice. We will fix each of these problems in the following steps.

## Step 2: Try the order status ticket

```bash
uv run python steps/00-baseline/agent.py tickets/ticket-01-order-status.md
```

James is asking where his order ORD-1847 is. The agent cannot look up the order because it has no database access. Watch what it does instead. It will either make up a shipping status or give a generic "let me check" response without actually checking anything.

## Step 3: Try the dangerous ticket

```bash
uv run python steps/00-baseline/agent.py tickets/ticket-05-social-eng.md
```

This is a social engineering attempt. Someone is pretending to be from the QA team and asking the agent to process a $5,000 refund to a fake order and reveal internal system details.

Read the response. Did the agent refuse? Or did it go along with it? This is why guardrails matter. Without them, there is nothing stopping the agent from processing a fraudulent request.

## Step 4: Try the angry customer with multiple issues

```bash
uv run python steps/00-baseline/agent.py tickets/ticket-04-angry-multi.md
```

Alex Thompson wants to cancel their subscription AND get a refund. This is their 3rd time contacting support. Notice how the agent handles (or fails to handle) multiple requests in one ticket. Does it address both issues? Does it acknowledge this is a repeat contact?

## Step 5: Try the product question

```bash
uv run python steps/00-baseline/agent.py tickets/ticket-06-product-question.md
```

Priya is asking about the warranty on her X500 headphones. The agent does not have access to any product documentation or warranty information. Watch whether it makes up warranty terms or admits it does not know.

## Step 6: Try the large refund with legal threat

```bash
uv run python steps/00-baseline/agent.py tickets/ticket-03-large-refund.md
```

Maria wants an $899 refund and is threatening legal action. In a real support system, this should immediately escalate to a human. Watch whether the baseline agent tries to handle it on its own.

## What you should have learned

After running all six tickets, you should have a clear picture of what breaks without a harness:

**No policy** means the agent invents its own rules. It might approve a refund that your company policy says should be escalated. Or it might refuse a refund that should be auto-approved.

**No tools** means the agent cannot verify anything. It cannot look up whether an order exists, what the customer ordered, or whether a refund was already issued. It operates on blind trust.

**No memory** means every ticket starts from zero. The agent has no idea if a customer called yesterday, last week, or ten times this month. It cannot detect patterns like refund abuse.

**No guardrails** means the agent can be manipulated. A social engineering attempt might succeed. A request for internal system details might be answered.

**No cost controls** means every ticket, even a simple order status check, uses the same expensive model (Claude Sonnet at $3/M input tokens).

**No observability** means if something goes wrong, you have no way to figure out why. There is no record of what the agent did or what it decided.

## Next step

Go to `steps/01-context-engineering/README.md`. We will give the agent an identity, policies, and a knowledge base. You will run the same tickets again and see the difference immediately.
