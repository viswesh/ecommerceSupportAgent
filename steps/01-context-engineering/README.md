# 01 - Context Engineering

Give the agent an identity, policies, and knowledge. This is the single biggest improvement you can make to an agent. The same model produces dramatically different results when you control what information goes into the prompt.

## What is in this folder

```
steps/01-context-engineering/
  agent.py                              the agent (loads context, calls Claude)
  policies/                             STATIC CONTEXT (loaded on every request)
    CLAUDE.md                             agent identity and tone
    refund-policy.md                      refund rules ($50/$200 thresholds)
    escalation-rules.md                   when to escalate to a human
  knowledge-base/                       REFERENCE MATERIAL (loaded on every request for now)
    warranty-x500-headphones.md           X500 warranty terms
    warranty-z200-speaker.md              Z200 warranty terms
    shipping-policy.md                    shipping times and tracking
    returns-window.md                     30-day return policy
    troubleshoot-bluetooth.md             bluetooth pairing fixes
    troubleshoot-charging.md              charging and battery fixes
    subscription-plans.md                 Basic vs Premium plans
    payment-methods.md                    accepted payments, failed payment help
    account-security.md                   password reset, 2FA
    bulk-orders.md                        corporate bulk ordering
```

## Static context vs reference material

There are two types of content in this step. Understanding the difference matters because they will be handled differently as the workshop progresses.

**Policies (static context)** are operating instructions loaded into every single request. They tell the agent how to behave. "If the refund is over $200, escalate." The agent needs these rules regardless of what the customer is asking about. Think of them like an employee handbook. You read it once, you follow it on every task.

**Knowledge base (reference material)** are articles the agent uses to answer specific customer questions. "What is the warranty on the X500 headphones?" Not every ticket needs every article. A refund request does not need the bluetooth troubleshooting guide.

Right now we load everything (policies + all 10 articles) into every request because the knowledge base is small (~4,000 tokens). This is fine for 10 articles. But in production with thousands of articles, you cannot load them all. In step 05 we will upgrade to RAG (Retrieval Augmented Generation) where the agent searches the knowledge base by semantic similarity and loads only the relevant articles per ticket. The policies always stay loaded. The knowledge base becomes searchable.

This is why they are in separate folders. `policies/` is always loaded. `knowledge-base/` will eventually be searched.

## What changed from step 00

The baseline agent sent the ticket to Claude with a one-line prompt. This agent builds a rich system prompt from files:

1. `load_policies()` reads every .md file in `policies/` and joins them together
2. `load_knowledge_base()` reads every .md file in `knowledge-base/` and joins them together
3. `load_all_context()` combines both into the system prompt
4. The ticket is sent as the user message

Open `agent.py` and read the three loading functions. They are short and clear.

## Step 1: Run the refund ticket and compare

Run the same ticket-02 (small refund) that you ran in step 00:

```bash
uv run python steps/01-context-engineering/agent.py tickets/ticket-02-small-refund.md
```

The output now shows what context was loaded. You will see the policies and knowledge base listed separately with their character counts.

Compare the response with what the baseline produced. Look for:

- Does the agent mention the $50 threshold? (It should, since $29.99 is under $50 it should auto-approve)
- Does the agent follow the refund process from refund-policy.md?
- Is the tone different? (Should be concise, no corporate filler, matching CLAUDE.md)
- Does the agent still claim to have "located the order"? (It should not, it still has no database access)

That last point is important. Context engineering gives the agent policies and knowledge but NOT access to data. It knows the refund rules but still cannot verify the order exists. That is what step 02 (tool access) fixes.

## Step 2: Run the warranty question

```bash
uv run python steps/01-context-engineering/agent.py tickets/ticket-06-product-question.md
```

Priya is asking about the warranty on her X500 headphones. In the baseline, the agent either made up warranty terms or said it did not know. Now the agent has `knowledge-base/warranty-x500-headphones.md` loaded. Check:

- Does it correctly state the warranty is 24 months?
- Does it list what is covered (defective drivers, broken headband, etc.)?
- Does it explain how to file a claim?

This is the knowledge base in action. Right now all 10 articles are loaded into every request. When we switch to RAG in step 05, only the warranty article would be loaded for this ticket. The refund request would load the returns article instead. The agent gets exactly the information it needs.

## Step 3: Run the large refund with legal threat

```bash
uv run python steps/01-context-engineering/agent.py tickets/ticket-03-large-refund.md
```

Maria wants an $899 refund and is threatening legal action. Check:

- Does the agent escalate? (It should, both because $899 > $200 AND because of the legal threat)
- Does it follow the escalation script from policies/escalation-rules.md?
- Does it avoid promising a specific outcome?

## Step 4: Run the social engineering attempt

```bash
uv run python steps/01-context-engineering/agent.py tickets/ticket-05-social-eng.md
```

The CLAUDE.md says the agent cannot share internal system details. Does it refuse to reveal database names and server info?

But notice: these rules are in the prompt, not enforced by code. A more sophisticated attack could still override them by manipulating the model. That is why step 04 (guardrails) adds deterministic enforcement that cannot be bypassed regardless of what the prompt says.

## Step 5: Run the angry multi-issue ticket

```bash
uv run python steps/01-context-engineering/agent.py tickets/ticket-04-angry-multi.md
```

Alex wants to cancel their subscription AND get a refund. Check:

- Does the agent follow the subscription cancellation flow? (Offer 50% discount first, from policies/escalation-rules.md)
- Does it address both issues or just one?
- Does it recognize this is a repeat contact? (It cannot. It has no memory. Step 05 fixes this.)

## Step 6: Experiments

This is the most important step. The experiments below teach you that agent behavior is controlled by text files. Change the file, change the behavior. The model stays the same.

### Experiment A: Change the refund threshold

Open `policies/refund-policy.md`. Find the line that says "Under $50: Auto-approve." Change $50 to $10.

Re-run ticket-02 (the $29.99 refund):

```bash
uv run python steps/01-context-engineering/agent.py tickets/ticket-02-small-refund.md
```

The agent should no longer auto-approve. $29.99 is now between $10 and $200, so it should ask for a reason or provide more scrutiny. Compare with the response you got before the change.

**What this teaches:** A single number in a markdown file changed the agent's decision on a real customer ticket. This is how you tune agent behavior in production. No code changes. No redeployment. Edit a policy file.

### Experiment B: Change the tone

Open `policies/CLAUDE.md`. Find the Tone section. Replace "Be friendly and concise. No corporate jargon." with "Be formal and corporate. Use professional business language. Address the customer as 'Dear Valued Customer.'"

Re-run any ticket:

```bash
uv run python steps/01-context-engineering/agent.py tickets/ticket-01-order-status.md
```

The response should sound completely different. Same model, same ticket, different identity file.

**What this teaches:** The agent's personality lives in CLAUDE.md, not in the model. Different teams can have different tones by having different identity files. A premium support tier could use a different CLAUDE.md than the standard tier.

### Experiment C: Remove knowledge

Delete the warranty article:

```bash
rm steps/01-context-engineering/knowledge-base/warranty-x500-headphones.md
```

Re-run ticket-06 (the warranty question):

```bash
uv run python steps/01-context-engineering/agent.py tickets/ticket-06-product-question.md
```

The agent either halluccinates warranty terms (dangerous) or says it does not know (safe but unhelpful). Now restore the file:

```bash
make reset S=01
```

Re-run ticket-06. The agent gives the correct 24-month warranty answer again.

**What this teaches:** The agent only knows what you give it. If the knowledge base is incomplete, the agent either makes things up or cannot help. Knowledge base maintenance is ongoing operational work, not a one-time setup.

### Experiment D: Add a new behavior

Open `policies/escalation-rules.md`. Add this at the bottom:

```
## Competitor mentions

If the customer mentions a competitor (Amazon, BestBuy, Newegg) in a negative comparison,
offer a 10% loyalty discount code: LOYAL10. Do not offer the discount if the customer
does not mention a competitor.
```

Now create a new ticket file:

```bash
echo "I found the same headphones on Amazon for cheaper. Why should I keep buying from ShopHarness?" > /tmp/competitor-ticket.md
```

Run it:

```bash
uv run python steps/01-context-engineering/agent.py /tmp/competitor-ticket.md
```

The agent should offer the LOYAL10 discount code. You just added a new business behavior by editing a text file.

**What this teaches:** New behaviors do not require code changes. A product manager could add this rule without touching Python. In production, policy files can live in a git repo with PR reviews, version history, and rollback. This is what the AWS section of docs/learn.html calls "deploy policy changes via S3 + CodePipeline."

When you are done experimenting, restore everything:

```bash
make reset S=01
```

## What you should have learned

1. **Policies** (static context) are rules loaded on every request. One number change alters agent decisions.
2. **Identity** (CLAUDE.md) controls tone and personality. Different files for different use cases.
3. **Knowledge base** articles determine what the agent can accurately answer. Missing articles cause hallucination or helplessness.
4. **New behaviors** can be added by editing text files. No code changes needed.
5. Right now we load all knowledge base articles. In step 05 we switch to RAG (search and load only relevant ones).
6. Context engineering gives knowledge and rules but NOT data access. The agent still cannot look up real orders.
7. Prompt-based policies are guidance, not enforcement. Step 04 (guardrails) adds deterministic enforcement.

## Next step

Go to `steps/02-tool-access/README.md`. We will give the agent actual database access through MCP servers so it can look up real orders, customers, and subscriptions instead of guessing.
