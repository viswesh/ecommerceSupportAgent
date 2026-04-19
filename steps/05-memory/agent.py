"""
05-memory: Agent with RAG knowledge base and Mem0 conversation memory.

What changed from 04-guardrails:
- Knowledge base uses RAG (semantic search) instead of loading all articles
- Agent recalls memories from past interactions before responding
- Agent stores memories after responding for future recall
- Same guardrails, orchestration, and MCP tools as before

Part 1 — RAG:
- Knowledge base articles are embedded in pgvector
- Agent searches for relevant articles per ticket instead of loading all 10
- Context is smaller and more focused (~400-800 tokens vs ~4k tokens)

Part 2 — Memory:
- Mem0 stores conversation facts in pgvector (embeddings) and Neo4j (relationships)
- Agent recalls past interactions with the same customer
- Agent stores what happened in this interaction for future recall

What is still missing:
- No cost controls, no observability, no sandbox

Usage:
    uv run python steps/05-memory/agent.py tickets/ticket-02-small-refund.md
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
)

# Load .env from project root
PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# Import RAG and memory modules from this step
STEP_DIR = Path(__file__).parent
sys.path.insert(0, str(STEP_DIR))
from rag import search_knowledge_base
from memory import recall_memories, store_memory

# --- Configuration ---
MAX_TURNS = 10
GUARDRAILS_CONFIG = Path(__file__).parent.parent / "04-guardrails" / "config"

# Context files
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

    # RAG: search for relevant articles instead of loading all
    print("[rag] Searching knowledge base...")
    knowledge = search_knowledge_base(ticket_content, top_k=2)
    print(f"[rag] Loaded {knowledge.count('---')} relevant articles")

    # Memory: recall past interactions with this customer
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


async def run_memory_agent(ticket_path: str):
    """Run the agent with RAG + memory + guardrails + orchestration."""

    with open(ticket_path, "r") as f:
        ticket_content = f.read()

    customer_id = extract_customer_id(ticket_content)

    # Build context with RAG and memory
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
    print("-" * 60)

    # Input guardrails
    print("\n[guardrails] Checking input rails...")
    input_allowed, input_message = await check_input_guardrails(rails, ticket_content)
    if not input_allowed:
        print(f"[guardrails] INPUT BLOCKED")
        print(f"\nAGENT RESPONSE:\n\n{input_message}")
        return

    print("[guardrails] Input passed.\n")
    print(f"AGENT WORKING (max {MAX_TURNS} turns)...\n")

    # Run agent via Claude Agent SDK
    options = ClaudeAgentOptions(
        system_prompt=context,
        max_turns=MAX_TURNS,
        model="claude-sonnet-4-20250514",
        mcp_servers={
            "shopharness": {
                "command": "uv",
                "args": ["run", "python", str(SERVER_PATH)],
            }
        },
        allowed_tools=[],
        permission_mode="bypassPermissions",
    )

    turn = 0
    final_result = None

    try:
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

        # Store memory for this interaction
        if customer_id and final_text:
            print(f"\n[memory] Storing interaction memory for {customer_id}...")
            store_memory(customer_id, ticket_content, final_text)
            print("[memory] Memory stored.")

        print(f"\n[stats] Turns used: {turn} / {MAX_TURNS}")
        print(f"[stats] Stop reason: {final_result.stop_reason}")
        if final_result.total_cost_usd:
            print(f"[stats] Cost: ${final_result.total_cost_usd:.4f}")


def main():
    if len(sys.argv) < 2:
        print("Usage: uv run python steps/05-memory/agent.py <ticket-file>")
        print("Example: uv run python steps/05-memory/agent.py tickets/ticket-02-small-refund.md")
        sys.exit(1)

    ticket_path = sys.argv[1]

    if not os.path.exists(ticket_path):
        print(f"Error: ticket file not found: {ticket_path}")
        sys.exit(1)

    print("=" * 60)
    print("MEMORY AGENT (step 05)")
    print("=" * 60)

    print(f"\nMax turns: {MAX_TURNS}")
    print(f"MCP server: {SERVER_PATH}")
    print(f"Guardrails: {GUARDRAILS_CONFIG}")
    print(f"RAG: pgvector (knowledge base)")
    print(f"Memory: Mem0 (pgvector)")

    asyncio.run(run_memory_agent(ticket_path))

    print("\n" + "=" * 60)
    print("COMPARE WITH STEP 04:")
    print("=" * 60)
    print("""
Run the same ticket against step 04 to see the difference:
  uv run python steps/04-guardrails/agent.py tickets/ticket-02-small-refund.md

What should be different:
  - Knowledge base uses RAG (fewer tokens, more relevant articles)
  - Agent recalls past interactions with the same customer
  - Agent stores memories after each interaction

What is still missing:
  - No cost controls, no observability, no sandbox

Next step: steps/06-cost-controls/README.md
""")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)  # Force exit — SDK background threads prevent clean shutdown
