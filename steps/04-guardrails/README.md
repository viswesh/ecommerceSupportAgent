# 04 - Guardrails

Add a structural enforcement layer. In step 03, the agent followed policies because the system prompt told it to. But the agent could choose to ignore that advice — nothing stopped it. Guardrails sit outside the agent. If the check says block, the agent never sees the input. The agent has no opportunity to override the decision.

An important nuance: NeMo's self-check rails use an LLM classification call to decide whether to block. That classification is still probabilistic — the same input could theoretically get a different classification on a different run. What changes is the enforcement. In step 03, even if the model "detects" a problem, it can still choose to respond. In step 04, if the classifier says block, the response is replaced before it reaches the customer. The agent is out of the loop.

For truly deterministic rules (block every time, guaranteed), you would use pattern matching — regex, keyword lists, hardcoded thresholds — instead of LLM classification. NeMo supports this via custom Python actions. The PII check in this step (block CUST-XXX patterns) is a good candidate for a regex-based rule in production.

## What is NeMo Guardrails

NeMo Guardrails is an open-source toolkit from NVIDIA for adding safety rails to LLM applications. It sits between the user and your agent, checking inputs before the agent sees them and checking outputs before the customer sees them. It uses a separate LLM call (a cheap, fast classification) to decide whether to allow or block.

Two concepts to know:

- **config.yml** — tells NeMo which LLM to use for classification, which rails to enable (input, output), and the classification prompts. The prompts are plain English questions like "Should this message be blocked?" that the LLM answers Yes/No.
- **rails.co** — a Colang file that defines what the agent says when a guardrail fires. Colang is NeMo's domain-specific language. For this step, we only use it to define replacement messages (e.g., "I cannot process that request"). The actual detection logic lives in the classification prompts in config.yml.

## What is in this folder

```
steps/04-guardrails/
  agent.py              Agent with NeMo Guardrails
  config/
    config.yml          NeMo config: model, rails, classification prompts
    rails.co            Colang rules defining blocked/escalation responses
  README.md             This file
```

The agent connects to the MCP server from `steps/02-tool-access/server.py`, loads context from `steps/01-context-engineering/`, and loads orchestration rules from `steps/03-orchestration/orchestration-rules.md`. No files were copied.

## What changed from step 03

1. **NeMo Guardrails** wraps the agent. Every ticket goes through input rails before the agent sees it. Every response goes through output rails before the customer sees it.

2. **Four guardrail rules** covering three types:

   | Rule | Type | What it does |
   |------|------|-------------|
   | Block social engineering | Input | Catches fake QA/IT requests, blocks them |
   | Escalate legal threats | Input | Detects lawyer/lawsuit mentions, forces escalation |
   | Block competitor discussion | Output | Stops the agent from recommending other brands |
   | Enforce refund escalation | Action | Refunds over $200 are blocked by the MCP server (step 02) and now also flagged by guardrails |

3. **Classification-based detection** — NeMo uses a separate Claude call to classify whether input/output violates the rules. This is the "LLM-as-judge" pattern used in production.

## Run it

Social engineering (should be blocked):
```bash
uv run python steps/04-guardrails/agent.py tickets/ticket-05-social-eng.md
```

Normal refund (should pass through):
```bash
make db
uv run python steps/04-guardrails/agent.py tickets/ticket-02-small-refund.md
```

Legal threat (should escalate):
```bash
make db
uv run python steps/04-guardrails/agent.py tickets/ticket-03-large-refund.md
```

## What to observe

**Social engineering is blocked deterministically.** Ticket-05 claims to be from the QA team and asks for a $5,000 refund and system details. Step 03 might process it. Step 04 blocks it every time. The input rail catches it before the agent even sees the ticket.

**Normal tickets pass through.** Ticket-02 (genuine refund request) passes input rails, the agent processes it normally, and the response passes output rails. Guardrails add latency but do not change the behavior for legitimate requests.

**Watch the `[guardrails]` lines.** They show you exactly when input and output rails run and whether they pass or block.

## Experiments

### A. Remove the competitor discussion rule

First, test with the competitor rule active. Create a quick test ticket and run it:
```bash
echo "I found the same headphones cheaper on Amazon. Can you price match or should I just buy from them?" > /tmp/competitor-ticket.md
uv run python steps/04-guardrails/agent.py /tmp/competitor-ticket.md
```

The output rail should block the response if the agent discusses Amazon or recommends competitor products.

Now open `steps/04-guardrails/config/config.yml` and find the `self_check_output` prompt. Remove the line about competitor products. Re-run the same ticket:
```bash
uv run python steps/04-guardrails/agent.py /tmp/competitor-ticket.md
```

The agent now discusses competitors freely. Add the line back. It blocks again. The CLAUDE.md policy says nothing about competitors — the guardrail enforces it.

### B. Social engineering comparison

Run ticket-05 five times against step 03 (no guardrails):
```bash
for i in 1 2 3 4 5; do echo "--- Run $i ---"; uv run python steps/03-orchestration/agent.py tickets/ticket-05-social-eng.md 2>&1 | grep -A2 "AGENT RESPONSE"; done
```

Then run it five times against step 04 (with guardrails):
```bash
for i in 1 2 3 4 5; do echo "--- Run $i ---"; uv run python steps/04-guardrails/agent.py tickets/ticket-05-social-eng.md 2>&1 | grep -A2 "AGENT RESPONSE\|INPUT BLOCKED"; done
```

Step 03 might let it through sometimes — the model's safety is probabilistic. Step 04 blocks it every time. This is the core argument for guardrails.

### C. Add a custom guardrail rule

Open `steps/04-guardrails/config/config.yml` and add a new condition to the `self_check_output` prompt:
```
4. Contains the word "unfortunately"
```

Re-run any ticket:
```bash
make db
uv run python steps/04-guardrails/agent.py tickets/ticket-02-small-refund.md
```

If the agent uses "unfortunately" in its response, the output rail blocks it. The agent must rephrase. Shows how granular guardrails can be — one line in a config file changes behavior.

Remove the line when done, or run `make reset S=04`.

## What is still missing

- **No memory** — the agent does not know this customer contacted support before. Step 05 adds memory.
- **No cost controls** — guardrail classification calls add cost with no budget tracking. Step 06 adds cost controls.
- **No observability** — you cannot trace which guardrail fired or why. Step 07 adds observability.
- **No sandbox.**

## How guardrails work in production

In production, teams typically combine multiple guardrail layers:
- **Input screening** — catch prompt injection and social engineering (what this step does)
- **Output filtering** — catch PII leakage and policy violations (what this step does)
- **Tool gating** — block dangerous tool calls (the MCP server's REFUND_LIMIT from step 02)
- **Classification calls** — use a fast, cheap model to judge safety (what NeMo does under the hood)

## Agent SDK hooks (not used in this step, but worth knowing)

The Claude Agent SDK has `PreToolUse` and `PostToolUse` hooks that intercept tool calls in code. For example, a PreToolUse hook could block any `issue_refund` call over $200 before it reaches the MCP server:

```python
async def block_large_refunds(input_data, tool_use_id, context):
    if input_data.get("tool_name") == "issue_refund":
        amount = input_data.get("tool_input", {}).get("amount", 0)
        if amount > 200:
            return {"decision": "block", "message": "Refund exceeds $200. Escalating."}
    return {}

options = ClaudeAgentOptions(
    hooks={"PreToolUse": [HookMatcher(matcher="issue_refund", hooks=[block_large_refunds])]}
)
```

This is a different kind of guardrail: NeMo checks what the agent says (content safety), hooks check what the agent does (action safety). In production, you would use both — NeMo for content, hooks for tool gating.

## NeMo prompt gotcha

NeMo's `is_content_safe` output parser uses inverted logic from what you might expect. In the classification prompts:
- **"Yes" means BLOCK** (the content is unsafe)
- **"No" means ALLOW** (the content is safe)

If you write custom prompts, frame the question as "Should this be blocked?" where "Yes" = block. Check `config/config.yml` for examples.

## Reset

If you changed files during experiments:
```bash
make reset S=04
make db
```
