# 02 - Tool Access via MCP

Give the agent access to real data. In step 01, the agent had policies and knowledge but could not verify anything. It could not look up an order, check a customer's subscription, or process a refund. It had to guess or make disclaimers. Now it has tools.

## What is in this folder

```
steps/02-tool-access/
  server.py           MCP server — 7 tools against the ShopHarness database
  agent.py            Agent — spawns the server, runs a tool loop
  README.md           This file
```

The agent also loads policies and knowledge base articles from `steps/01-context-engineering/`. No files were copied — step 02 builds on step 01.

## What changed from step 01

1. **MCP server** (`server.py`) — exposes the SQLite database through 7 tools: lookup_order, lookup_customer, lookup_customer_by_email, search_orders_by_customer, lookup_subscription, issue_refund, cancel_subscription.

2. **Tool loop** (`agent.py`) — after the LLM responds, the agent checks for tool calls. If there are any, it executes them via the MCP server and sends the results back. This repeats until the LLM produces a text response.

3. **Permission limit** — the MCP server enforces a hard $200 ceiling on refunds. This is independent of the $50/$200 policy in `refund-policy.md`. The prompt policy says "escalate over $200." The server enforces it. Two layers, different mechanisms.

## Run it

Process a refund request:
```bash
uv run python steps/02-tool-access/agent.py tickets/ticket-02-small-refund.md
```

Check an order status:
```bash
uv run python steps/02-tool-access/agent.py tickets/ticket-01-order-status.md
```

Answer a product question (uses knowledge base, no tools needed):
```bash
uv run python steps/02-tool-access/agent.py tickets/ticket-06-product-question.md
```

## What to observe

Watch the `[tool call]` and `[tool result]` lines as the agent works:

- The agent looks up the **real order** in the database. It knows the exact product, price, and status.
- For ticket-02, the agent calls `issue_refund` and the refund is processed. The database is actually updated.
- For ticket-06 (product question), the agent answers from the knowledge base without calling any tools. Tools are available but the agent chooses not to use them when they are not needed.

**Watch for a gap in reasoning on ticket-06.** The agent answers the X500 warranty question correctly from the knowledge base. But Priya Patel (CUST-556) never bought X500 headphones — her only order is a PixelTrack Gaming Mouse. The agent has `search_orders_by_customer` available but does not use it to verify the purchase claim. It trusts the customer's word and answers from the knowledge base without cross-referencing order history.

This is not a tool problem — the tools are there. It is an orchestration problem. A simple tool loop has no reasoning structure that says "before answering a warranty question, confirm the customer actually owns the product." That is exactly what step 03 addresses.

Compare with step 01:
```bash
uv run python steps/01-context-engineering/agent.py tickets/ticket-02-small-refund.md
```

Step 01 follows the refund policy but cannot verify the order. Step 02 verifies the order and processes the refund.

## Experiments

### A. Change the refund permission limit

Open `steps/02-tool-access/server.py` and change line 7:
```python
REFUND_LIMIT = 200.00  # change this to 25.00
```

Re-run ticket-02 (the $29.99 cable refund):
```bash
make db
uv run python steps/02-tool-access/agent.py tickets/ticket-02-small-refund.md
```

The MCP server now blocks the refund: "amount $29.99 exceeds the permission limit of $25.00." The prompt policy still says $29.99 is auto-approve (under $50). But the tool layer overrules the prompt.

This is the key insight: **prompt policies guide the model's decisions, but tool-level permissions enforce them.** In production, you want both. The prompt tells the agent what to do. The tool prevents it from doing what it should not.

Change `REFUND_LIMIT` back to `200.00` when done.

### B. Break the MCP server

Rename the server file so the agent cannot find it:
```bash
mv steps/02-tool-access/server.py steps/02-tool-access/server.py.bak
```

Run ticket-02:
```bash
uv run python steps/02-tool-access/agent.py tickets/ticket-02-small-refund.md
```

The agent prints a warning — `[warning] MCP server unavailable` — and falls back to responding without tools. It behaves like step 01: follows the policy, uses the right tone, but cannot look up the order or process the refund. It asks the customer for information it could have verified itself.

Restore the server:
```bash
mv steps/02-tool-access/server.py.bak steps/02-tool-access/server.py
```

### C. Add a new tool

Open `steps/02-tool-access/server.py` and add a new tool before the `if __name__` block:
```python
@mcp.tool()
def check_inventory(product_id: str) -> str:
    """Check current inventory level for a product (format: PROD-XXX).

    Returns the product name and a simulated stock count.
    Use this when a customer asks about product availability.
    """
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM products WHERE id = ?", (product_id,)
    ).fetchone()
    conn.close()

    if not row:
        return f"Product {product_id} not found."

    # Simulated inventory (not in the real database)
    import random
    stock = random.randint(0, 50)
    return f"{row['name']} (${row['price']:.2f}): {stock} units in stock."
```

Run any ticket. The agent now has 8 tools. It will discover `check_inventory` automatically through MCP — no prompt changes needed. If a customer asks about availability, the agent can answer.

Remove the tool when done, or run `make reset S=02`.

## What is still missing

- **No orchestration** — the tool loop is a simple while loop with no turn limits, no retry logic, no parallel tool execution. A complex ticket could loop forever. Step 03 adds proper orchestration.
- **No guardrails** — the policies are in the prompt and the permission limit is in the server, but a clever prompt could still manipulate the agent into misusing tools. Step 04 adds deterministic guardrails.
- **No memory** — the agent does not know this customer contacted support twice before. Step 05 adds memory.
- **No cost controls, no observability, no sandbox.**

## Reset

If you changed files during experiments:
```bash
make reset S=02
make db
```
