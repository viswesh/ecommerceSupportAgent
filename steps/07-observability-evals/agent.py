"""
07-observability-evals: Agent with Langfuse session-level tracing and evals.

What changed from 06-cost-controls:
- Langfuse traces each ticket as a single session trace
- Each turn (LLM call, tool call) is a nested span inside the trace
- One trace per ticket — not one trace per API call
- Eval scores attach to the session trace

What this demonstrates:
- Session-level observability: see the full journey of a ticket in one view
- Nested spans: LLM calls, tool calls, guardrail checks, memory recall
- Cost and latency per turn and per session
- Eval scores on the same trace you debug

What is still missing:
- No sandbox

Usage:
    uv run python steps/07-observability-evals/agent.py tickets/ticket-02-small-refund.md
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
from langfuse import Langfuse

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
MODEL = os.environ.get("SUPPORT_AGENT_MODEL", "claude-sonnet-4-20250514")
LITELLM_URL = "http://localhost:4000"
LITELLM_KEY = os.environ.get("LITELLM_VIRTUAL_KEY", "sk-shopharness-workshop")

GUARDRAILS_CONFIG = Path(__file__).parent.parent / "04-guardrails" / "config"
CONTEXT_DIR = Path(__file__).parent.parent / "01-context-engineering"
SERVER_PATH = Path(__file__).parent.parent / "02-tool-access" / "server.py"

# Langfuse config
LANGFUSE_HOST = "http://localhost:3000"
LANGFUSE_PUBLIC_KEY = "pk-lf-shopharness"
LANGFUSE_SECRET_KEY = "sk-lf-shopharness"


def get_langfuse() -> Langfuse:
    return Langfuse(
        public_key=LANGFUSE_PUBLIC_KEY,
        secret_key=LANGFUSE_SECRET_KEY,
        host=LANGFUSE_HOST,
    )


def load_policies() -> str:
    policy_parts = []
    policy_dir = CONTEXT_DIR / "policies"
    if policy_dir.exists():
        for policy_file in sorted(policy_dir.glob("*.md")):
            policy_parts.append(policy_file.read_text())
    return "\n\n---\n\n".join(policy_parts)


def load_orchestration_rules() -> str:
    rules_path = Path(__file__).parent.parent / "03-orchestration" / "orchestration-rules.md"
    if rules_path.exists():
        return rules_path.read_text()
    return ""


def extract_customer_id(ticket_content: str) -> str:
    import sqlite3
    match = re.search(r"(?:Customer ID|CUST)[-:\s]*(CUST-\d+)", ticket_content)
    if match:
        return match.group(1)
    order_match = re.search(r"ORD-\d+", ticket_content)
    if order_match:
        db_path = PROJECT_ROOT / "db" / "shopharness.db"
        conn = sqlite3.connect(str(db_path))
        row = conn.execute("SELECT customer_id FROM orders WHERE id = ?", (order_match.group(0),)).fetchone()
        conn.close()
        if row:
            return row[0]
    return ""


def load_output_rules() -> list[dict]:
    import yaml
    config_path = GUARDRAILS_CONFIG / "config.yml"
    if config_path.exists():
        with open(config_path) as f:
            data = yaml.safe_load(f)
        return data.get("output_rules", [])
    return []


def apply_output_rules(response_text: str, rules: list[dict]) -> tuple[str, list[str]]:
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


async def run_observed_agent(ticket_path: str):
    """Run the agent with Langfuse session-level tracing."""

    with open(ticket_path, "r") as f:
        ticket_content = f.read()

    ticket_name = Path(ticket_path).stem
    customer_id = extract_customer_id(ticket_content)

    # Initialize Langfuse — create one trace for this entire ticket session
    langfuse = get_langfuse()
    trace_id = Langfuse.create_trace_id(seed=f"{ticket_name}-{customer_id}")

    # Use the top-level agent observation as the session trace
    root = langfuse.start_observation(
        name=f"ticket:{ticket_name}",
        as_type="agent",
        input=ticket_content,
        metadata={
            "ticket_file": ticket_path,
            "customer_id": customer_id,
            "model": MODEL,
        },
    )
    print(f"[trace] Session trace created")

    # --- RAG (as a span) ---
    rag_span = root.start_observation(name="rag:search_knowledge_base", as_type="retriever")
    print("[rag] Searching knowledge base...")
    knowledge = search_knowledge_base(ticket_content, top_k=2)
    article_count = knowledge.count('---')
    rag_span.update(output=f"{article_count} articles loaded")
    rag_span.end()
    print(f"[rag] Loaded {article_count} relevant articles")

    # --- Memory recall (as a span) ---
    memory_span = root.start_observation(name="memory:recall", as_type="retriever")
    memories = ""
    if customer_id:
        print(f"[memory] Recalling memories for {customer_id}...")
        memories = recall_memories(customer_id, ticket_content)
        if memories:
            memory_span.update(output="Found past interactions")
            memory_span.end()
            print(f"[memory] Found past interactions")
        else:
            memory_span.update(output="No past interactions")
            memory_span.end()
            print(f"[memory] No past interactions found")
    else:
        memory_span.update(output="No customer ID")
        memory_span.end()

    # Build context
    policies = load_policies()
    orchestration = load_orchestration_rules()
    parts = [policies, knowledge, orchestration]
    if memories:
        parts.append(memories)
    context = "\n\n===\n\n".join(parts)

    # --- Guardrails init (as a span) ---
    guardrails_span = root.start_observation(name="guardrails:init", as_type="guardrail")
    print("\n[guardrails] Loading guardrails config...")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        config = RailsConfig.from_path(str(GUARDRAILS_CONFIG))
        rails = LLMRails(config)
    output_rules = load_output_rules()
    guardrails_span.update(output=f"{len(output_rules)} regex rules loaded")
    guardrails_span.end()
    print(f"[guardrails] Loaded ({len(output_rules)} regex rules).\n")

    print(f"INPUT TICKET:\n{ticket_content}")
    print(f"[context] Total context: {len(context):,} characters")
    print(f"[cost] Model: {MODEL}")
    print(f"[cost] LiteLLM proxy: {LITELLM_URL}")
    print("-" * 60)

    # --- Input guardrails (as a span) ---
    input_guard_span = root.start_observation(name="guardrails:input_check", as_type="guardrail", input=ticket_content[:200])
    print("\n[guardrails] Checking input rails...")
    input_allowed, input_message = await check_input_guardrails(rails, ticket_content)
    if not input_allowed:
        input_guard_span.update(output="BLOCKED")
        input_guard_span.end()
        root.update(output=input_message)
        root.end()
        langfuse.flush()
        print(f"[guardrails] INPUT BLOCKED")
        print(f"\nAGENT RESPONSE:\n\n{input_message}")
        return
    input_guard_span.update(output="PASSED")
    input_guard_span.end()
    print("[guardrails] Input passed.\n")

    # Pre-check model access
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
            print(f"[error] Example: export SUPPORT_AGENT_MODEL=claude-haiku-4-5")
            root.update(output="Model access denied", metadata={"error": "model_access_denied"})
            root.end()
            langfuse.flush()
            return
    except httpx.ConnectError:
        print(f"[error] Cannot reach LiteLLM at {LITELLM_URL}.")
        root.update(output="LiteLLM unreachable", metadata={"error": "litellm_unreachable"})
        root.end()
        langfuse.flush()
        return
    except Exception as e:
        print(f"[error] LiteLLM pre-check failed: {e}")
        return

    print(f"AGENT WORKING (max {MAX_TURNS} turns, model={MODEL})...\n")

    # --- Agent loop (each turn as a span) ---
    options = ClaudeAgentOptions(
        system_prompt=context,
        max_turns=MAX_TURNS,
        model=MODEL,
        thinking={"type": "disabled"},
        effort=None,
        mcp_servers={
            "shopharness": {
                "command": "uv",
                "args": ["run", "python", str(SERVER_PATH)],
            }
        },
        allowed_tools=["mcp__shopharness"],
        permission_mode="bypassPermissions",
        setting_sources=[],
        extra_args={"strict-mcp-config": None},
        env={
            "ANTHROPIC_BASE_URL": LITELLM_URL,
            "ANTHROPIC_API_KEY": LITELLM_KEY,
        },
    )

    turn = 0
    final_result = None

    try:
        async with asyncio.timeout(30):
            async for message in query(
                prompt=f"Handle this customer support ticket:\n\n{ticket_content}",
                options=options,
            ):
                if isinstance(message, AssistantMessage):
                    turn += 1
                    turn_span = root.start_observation(name=f"turn:{turn}", as_type="span", metadata={"turn": turn})

                    for block in message.content:
                        if isinstance(block, ToolUseBlock):
                            tool_span = root.start_observation(
                                name=f"tool:{block.name}",
                                as_type="tool",
                                input=json.dumps(block.input),
                                metadata={"turn": turn},
                            )
                            tool_span.end()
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

                    turn_span.end()

                elif isinstance(message, ResultMessage):
                    final_result = message

    except asyncio.TimeoutError:
        print(f"\n[error] Agent timed out after 30 seconds.")
        root.update(output="Timeout", metadata={"error": "timeout"})
        root.end()
        langfuse.flush()
        return
    except Exception as e:
        print(f"\n[error] Agent failed: {e}")
        root.update(output=str(e), metadata={"error": str(type(e).__name__)})
        root.end()
        langfuse.flush()
        return

    if final_result:
        agent_response_text = final_result.result or ""

        # --- Output guardrails (as a span) ---
        output_guard_span = root.start_observation(name="guardrails:output_check", as_type="guardrail")
        print("-" * 60)
        print("\n[guardrails] Checking output rails...")
        final_text, was_modified = await check_output_guardrails(rails, agent_response_text, output_rules)
        output_guard_span.update(output="modified" if was_modified else "passed")
        output_guard_span.end()

        if was_modified:
            print(f"[guardrails] Response was modified by output rails.\n")
        else:
            print("[guardrails] Output passed.\n")

        if final_result.stop_reason == "max_turns":
            print(f"[max turns reached] Agent used all {MAX_TURNS} turns.")
            print("Escalating remaining issues to human reviewer.\n")

        print(f"AGENT RESPONSE:\n\n{final_text}")

        # Store memory (as a span)
        if customer_id and final_text:
            memory_store_span = root.start_observation(name="memory:store", as_type="span")
            print(f"\n[memory] Storing interaction memory for {customer_id}...")
            store_memory(customer_id, ticket_content, final_text)
            memory_store_span.end()
            print("[memory] Memory stored.")

        # End the session trace with final output
        root.update(output=final_text)
        root.end()

        print(f"\n[stats] Turns used: {turn} / {MAX_TURNS}")
        print(f"[stats] Model: {MODEL}")
        print(f"[stats] Stop reason: {final_result.stop_reason}")
        if final_result.total_cost_usd:
            print(f"[stats] Cost: ${final_result.total_cost_usd:.4f}")
        print(f"[trace] View in Langfuse: {LANGFUSE_HOST}")

    # Flush traces to Langfuse
    langfuse.flush()


def main():
    if len(sys.argv) < 2:
        print("Usage: uv run python steps/07-observability-evals/agent.py <ticket-file>")
        print("Example: uv run python steps/07-observability-evals/agent.py tickets/ticket-02-small-refund.md")
        sys.exit(1)

    ticket_path = sys.argv[1]

    if not os.path.exists(ticket_path):
        print(f"Error: ticket file not found: {ticket_path}")
        sys.exit(1)

    print("=" * 60)
    print("OBSERVED AGENT (step 07)")
    print("=" * 60)

    print(f"\nModel: {MODEL}")
    print(f"Max turns: {MAX_TURNS}")
    print(f"LiteLLM: {LITELLM_URL}")
    print(f"Langfuse: {LANGFUSE_HOST}")
    print(f"MCP server: {SERVER_PATH}")
    print(f"Guardrails: {GUARDRAILS_CONFIG}")
    print(f"RAG: pgvector")
    print(f"Memory: Mem0")

    asyncio.run(run_observed_agent(ticket_path))

    print("\n" + "=" * 60)
    print("COMPARE WITH STEP 06:")
    print("=" * 60)
    print(f"""
What should be different:
  - One trace per ticket in Langfuse (not one per API call)
  - Nested spans: RAG, memory, guardrails, each turn, tool calls
  - View full session at {LANGFUSE_HOST}

What is still missing:
  - No sandbox

Next step: steps/08-sandbox/README.md
""")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)
