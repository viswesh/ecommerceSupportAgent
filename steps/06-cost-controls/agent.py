"""
06-cost-controls: Agent with LiteLLM cost controls.

What changed from 05-memory:
- Local LiteLLM proxy sits between agent and upstream API
- Virtual keys give each team their own API key with budget and rate limits
- LiteLLM dashboard shows spend per key, per model at localhost:4000/ui
- Every request is tracked with team, model, tokens, and cost

What this demonstrates:
- Virtual keys enforce per-team budgets (key hits limit, requests are rejected)
- Spend tracking shows which team/agent is spending what
- Model access controls restrict which models a key can use
- Dashboard visibility drives cost optimization decisions

What is still missing:
- No observability (cannot trace individual turns or debug failures)
- No sandbox

Usage:
    uv run python steps/06-cost-controls/agent.py tickets/ticket-02-small-refund.md
"""

import sys
import os

# Suppress all dependency warnings before any imports
os.environ["PYTHONWARNINGS"] = "ignore"
import warnings
warnings.filterwarnings("ignore")
warnings.simplefilter("ignore")

import re
import asyncio
import json
import logging
from pathlib import Path
from dotenv import load_dotenv

logging.getLogger("neo4j").setLevel(logging.CRITICAL)
logging.getLogger("psycopg.pool").setLevel(logging.CRITICAL)

from nemoguardrails import RailsConfig, LLMRails
from nemoguardrails.rails.llm.options import RailType
from claude_agent_sdk import (
    query,
    ClaudeAgentOptions,
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
    ToolResultBlock,
    ThinkingConfigDisabled,
)

# Load .env from project root
PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# Import RAG and memory from step 05
STEP_05_DIR = Path(__file__).parent.parent / "05-memory"
sys.path.insert(0, str(STEP_05_DIR))
from rag import search_knowledge_base
from memory import recall_memories, store_memory

# --- Configuration ---
MAX_TURNS = 10
# Model and key are set via environment variables.
# The team admin provisions the key, the developer sets the model to match.
MODEL = os.environ.get("SUPPORT_AGENT_MODEL", "claude-sonnet-4-20250514")
LITELLM_URL = "http://localhost:4000"
LITELLM_KEY = os.environ.get("LITELLM_VIRTUAL_KEY", "sk-shopharness-workshop")

GUARDRAILS_CONFIG = Path(__file__).parent.parent / "04-guardrails" / "config"
CONTEXT_DIR = Path(__file__).parent.parent / "01-context-engineering"
SERVER_PATH = Path(__file__).parent.parent / "02-tool-access" / "server.py"


def load_policies() -> str:
    """Load policy files from step 01."""
    policy_parts = []
    policy_dir = CONTEXT_DIR / "policies"
    if policy_dir.exists():
        for policy_file in sorted(policy_dir.glob("*.md")):
            policy_parts.append(policy_file.read_text())
    return "\n\n---\n\n".join(policy_parts)


def load_orchestration_rules() -> str:
    """Load orchestration rules from step 03."""
    rules_path = Path(__file__).parent.parent / "03-orchestration" / "orchestration-rules.md"
    if rules_path.exists():
        return rules_path.read_text()
    return ""


def extract_customer_id(ticket_content: str) -> str:
    """Extract customer ID from ticket text, or look it up from order ID."""
    import sqlite3
    match = re.search(r"(?:Customer ID|CUST)[-:\s]*(CUST-\d+)", ticket_content)
    if match:
        return match.group(1)

    # No customer ID in text — try looking up from order ID
    order_match = re.search(r"ORD-\d+", ticket_content)
    if order_match:
        db_path = PROJECT_ROOT / "db" / "shopharness.db"
        conn = sqlite3.connect(str(db_path))
        row = conn.execute("SELECT customer_id FROM orders WHERE id = ?", (order_match.group(0),)).fetchone()
        conn.close()
        if row:
            return row[0]

    return ""


def build_context(ticket_content: str, customer_id: str) -> str:
    """Build the system prompt with policies, RAG knowledge, orchestration rules, and memory."""
    policies = load_policies()
    orchestration = load_orchestration_rules()

    print("[rag] Searching knowledge base...")
    knowledge = search_knowledge_base(ticket_content, top_k=2)
    print(f"[rag] Loaded {knowledge.count('---')} relevant articles")

    memories = ""
    if customer_id:
        print(f"[memory] Recalling memories for {customer_id}...")
        memories = recall_memories(customer_id, ticket_content)
        if memories:
            print(f"[memory] Found past interactions")
        else:
            print(f"[memory] No past interactions found")

    parts = [policies, knowledge, orchestration]
    if memories:
        parts.append(memories)

    return "\n\n===\n\n".join(parts)


def load_output_rules() -> list[dict]:
    """Load deterministic output rules from step 04 config."""
    import yaml
    config_path = GUARDRAILS_CONFIG / "config.yml"
    if config_path.exists():
        with open(config_path) as f:
            data = yaml.safe_load(f)
        return data.get("output_rules", [])
    return []


def apply_output_rules(response_text: str, rules: list[dict]) -> tuple[str, list[str]]:
    """Apply deterministic regex rules to the response."""
    reasons = []
    text = response_text
    for rule in rules:
        pattern = re.compile(rule["pattern"], re.IGNORECASE)
        action = rule.get("action", "block")
        if action == "replace" and pattern.search(text):
            replacement = rule.get("replacement", "")
            text = pattern.sub(replacement, text)
            reasons.append(f"{rule['reason']} (replaced)")
        elif action == "block" and pattern.search(text):
            reasons.append(f"{rule['reason']} (blocked)")
            return rule.get("message", "I can help you with that."), reasons
    return text, reasons


async def check_input_guardrails(rails: LLMRails, ticket_content: str) -> tuple[bool, str]:
    """Run input guardrails on the ticket."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = await rails.check_async(
            messages=[{"role": "user", "content": ticket_content}],
            rail_types=[RailType.INPUT],
        )
    if result.status == "blocked":
        return False, result.content
    return True, ""


async def check_output_guardrails(rails: LLMRails, response_text: str, output_rules: list[dict]) -> tuple[str, bool]:
    """Run output guardrails: regex first, then NeMo."""
    text, reasons = apply_output_rules(response_text, output_rules)
    was_modified = len(reasons) > 0
    for reason in reasons:
        print(f"[guardrails] Regex rule: {reason}")
    if any("(blocked)" in r for r in reasons):
        return text, True
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = await rails.check_async(
            messages=[
                {"role": "user", "content": "customer ticket"},
                {"role": "assistant", "content": text},
            ],
            rail_types=[RailType.OUTPUT],
        )
    if result.status == "blocked":
        return result.content, True
    return text, was_modified


async def run_cost_controlled_agent(ticket_path: str):
    """Run the agent with LiteLLM cost controls."""

    with open(ticket_path, "r") as f:
        ticket_content = f.read()

    customer_id = extract_customer_id(ticket_content)
    context = build_context(ticket_content, customer_id)

    # Initialize guardrails
    print("\n[guardrails] Loading guardrails config...")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        config = RailsConfig.from_path(str(GUARDRAILS_CONFIG))
        rails = LLMRails(config)
    output_rules = load_output_rules()
    print(f"[guardrails] Loaded ({len(output_rules)} regex rules).\n")

    print(f"INPUT TICKET:\n{ticket_content}")
    print(f"[context] Total context: {len(context):,} characters")
    print(f"[cost] Model: {MODEL}")
    print(f"[cost] LiteLLM proxy: {LITELLM_URL}")
    print("-" * 60)

    # Input guardrails
    print("\n[guardrails] Checking input rails...")
    input_allowed, input_message = await check_input_guardrails(rails, ticket_content)
    if not input_allowed:
        print(f"[guardrails] INPUT BLOCKED")
        print(f"\nAGENT RESPONSE:\n\n{input_message}")
        return

    print("[guardrails] Input passed.\n")

    # Pre-check: verify the virtual key can access the requested model
    # Uses the Anthropic-native endpoint (same as Agent SDK)
    import httpx
    try:
        resp = httpx.post(
            f"{LITELLM_URL}/v1/messages",
            headers={
                "x-api-key": LITELLM_KEY,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json={"model": MODEL, "messages": [{"role": "user", "content": "test"}], "max_tokens": 1},
            timeout=15,
        )
        if resp.status_code in (401, 403) or "not allowed" in resp.text.lower():
            print(f"[error] Model {MODEL} is not allowed for this virtual key.")
            print(f"[error] Either change SUPPORT_AGENT_MODEL to an allowed model, or use a key that allows {MODEL}.")
            print(f"[error] Example: export SUPPORT_AGENT_MODEL=claude-haiku-4-5")
            return
    except httpx.ConnectError:
        print(f"[error] Cannot reach LiteLLM at {LITELLM_URL}. Is the container running?")
        return
    except Exception as e:
        print(f"[error] LiteLLM pre-check failed: {e}")
        return

    print(f"AGENT WORKING (max {MAX_TURNS} turns, model={MODEL})...\n")

    options = ClaudeAgentOptions(
        system_prompt=context,
        max_turns=MAX_TURNS,
        model=MODEL,
        thinking={"type": "disabled"},  # Proxy doesn't support adaptive thinking
        effort=None,
        mcp_servers={
            "shopharness": {
                "command": "uv",
                "args": ["run", "python", str(SERVER_PATH)],
            }
        },
        allowed_tools=["mcp__shopharness"],  # Only allow our MCP tools
        permission_mode="bypassPermissions",
        setting_sources=[],  # Don't load global settings
        extra_args={"strict-mcp-config": None},  # Only use MCP servers from this config, ignore user's remote MCPs
        env={
            "ANTHROPIC_BASE_URL": LITELLM_URL,
            "ANTHROPIC_API_KEY": LITELLM_KEY,
        },
    )

    turn = 0
    final_result = None

    try:
        async with asyncio.timeout(30):  # 30 second timeout
            async for message in query(
                prompt=f"Handle this customer support ticket:\n\n{ticket_content}",
                options=options,
            ):
                if isinstance(message, AssistantMessage):
                    turn += 1
                    for block in message.content:
                        if isinstance(block, ToolUseBlock):
                            print(f"[turn {turn}/{MAX_TURNS}] {block.name}({json.dumps(block.input)})")
                        elif isinstance(block, ToolResultBlock):
                            content = block.content
                            if isinstance(content, list):
                                content = content[0].get("text", str(content)) if content else ""
                            elif not isinstance(content, str):
                                content = str(content)
                            preview = content[:200] + "..." if len(content) > 200 else content
                            print(f"[turn {turn}/{MAX_TURNS}] Result: {preview}\n")
                        elif isinstance(block, TextBlock):
                            print(f"[turn {turn}/{MAX_TURNS}] Agent: {block.text}\n")
                elif isinstance(message, ResultMessage):
                    final_result = message

    except asyncio.TimeoutError:
        print(f"\n[error] Agent timed out after 30 seconds. Check if LiteLLM is running and the virtual key has access to model {MODEL}.")
        return
    except Exception as e:
        print(f"\n[error] Agent failed: {e}")
        return

    if final_result:
        agent_response_text = final_result.result or ""

        # Output guardrails
        print("-" * 60)
        print("\n[guardrails] Checking output rails...")
        final_text, was_modified = await check_output_guardrails(rails, agent_response_text, output_rules)

        if was_modified:
            print(f"[guardrails] Response was modified by output rails.\n")
        else:
            print("[guardrails] Output passed.\n")

        if final_result.stop_reason == "max_turns":
            print(f"[max turns reached] Agent used all {MAX_TURNS} turns.")
            print("Escalating remaining issues to human reviewer.\n")

        print(f"AGENT RESPONSE:\n\n{final_text}")

        # Store memory
        if customer_id and final_text:
            print(f"\n[memory] Storing interaction memory for {customer_id}...")
            store_memory(customer_id, ticket_content, final_text)
            print("[memory] Memory stored.")

        print(f"\n[stats] Turns used: {turn} / {MAX_TURNS}")
        print(f"[stats] Model: {MODEL}")
        print(f"[stats] Stop reason: {final_result.stop_reason}")
        if final_result.total_cost_usd:
            print(f"[stats] Cost: ${final_result.total_cost_usd:.4f}")


def main():
    if len(sys.argv) < 2:
        print("Usage: uv run python steps/06-cost-controls/agent.py <ticket-file>")
        print("Example: uv run python steps/06-cost-controls/agent.py tickets/ticket-02-small-refund.md")
        sys.exit(1)

    ticket_path = sys.argv[1]

    if not os.path.exists(ticket_path):
        print(f"Error: ticket file not found: {ticket_path}")
        sys.exit(1)

    print("=" * 60)
    print("COST-CONTROLLED AGENT (step 06)")
    print("=" * 60)

    print(f"\nModel: {MODEL}")
    print(f"Max turns: {MAX_TURNS}")
    print(f"LiteLLM: {LITELLM_URL}")
    print(f"MCP server: {SERVER_PATH}")
    print(f"Guardrails: {GUARDRAILS_CONFIG}")
    print(f"RAG: pgvector")
    print(f"Memory: Mem0")

    asyncio.run(run_cost_controlled_agent(ticket_path))

    print("\n" + "=" * 60)
    print("COMPARE WITH STEP 05:")
    print("=" * 60)
    print(f"""
What should be different:
  - Requests route through LiteLLM (check dashboard at {LITELLM_URL}/ui)
  - Cost is tracked per model
  - Change MODEL constant to see cost/quality tradeoffs

What is still missing:
  - No observability (no trace-level debugging)
  - No sandbox

Next step: steps/07-observability/README.md
""")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)  # Force exit — SDK background threads prevent clean shutdown
