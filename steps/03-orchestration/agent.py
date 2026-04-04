"""
03-orchestration: Agent with Claude Agent SDK orchestration.

What changed from 02-tool-access:
- Manual tool loop replaced with Claude Agent SDK
- max_turns control prevents runaway agents
- Turn-by-turn visibility shows the think-act-observe cycle
- Graceful escalation when the agent runs out of turns
- System prompt includes orchestration guidance for multi-issue tickets

What this demonstrates:
- The agent adapts its tool usage to ticket complexity
- Simple tickets use 1-2 turns, complex multi-issue tickets use more
- When the agent hits the turn limit, it escalates instead of crashing
- The SDK manages the tool loop, MCP connection, and message handling

What is still missing:
- No guardrails (prompt policies can still be overridden)
- No memory (no history of past interactions)
- No cost controls, no observability, no sandbox

Usage:
    uv run python steps/03-orchestration/agent.py tickets/ticket-02-small-refund.md
"""

import sys
import os
import asyncio
import json
from pathlib import Path
from dotenv import load_dotenv
from claude_agent_sdk import (
    query,
    ClaudeAgentOptions,
    AssistantMessage,
    ResultMessage,
    SystemMessage,
    TextBlock,
    ToolUseBlock,
    ToolResultBlock,
)

# Load .env from project root
PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# --- Configuration ---
MAX_TURNS = 10  # Agent stops after this many turns

# Context files live in step 01 (no duplication)
CONTEXT_DIR = Path(__file__).parent.parent / "01-context-engineering"

# MCP server lives in step 02 (no duplication)
SERVER_PATH = Path(__file__).parent.parent / "02-tool-access" / "server.py"


def load_policies() -> str:
    """Load policy files from step 01. These are ALWAYS included."""
    policy_parts = []
    policy_dir = CONTEXT_DIR / "policies"
    if policy_dir.exists():
        for policy_file in sorted(policy_dir.glob("*.md")):
            policy_parts.append(policy_file.read_text())
    return "\n\n---\n\n".join(policy_parts)


def load_knowledge_base() -> str:
    """Load knowledge base articles from step 01."""
    kb_parts = []
    kb_dir = CONTEXT_DIR / "knowledge-base"
    if kb_dir.exists():
        kb_parts.append(
            "# Knowledge Base Articles\n\n"
            "Use these to answer customer questions about products, policies, and troubleshooting."
        )
        for article in sorted(kb_dir.glob("*.md")):
            kb_parts.append(article.read_text())
    return "\n\n---\n\n".join(kb_parts)


ORCHESTRATION_INSTRUCTIONS = """

===

# Orchestration Rules

You have a limited number of turns to resolve this ticket. Each tool call counts as part of a turn.

- For multi-issue tickets, address the most urgent issue first.
- Always verify data before taking action (look up orders before issuing refunds).
- If you cannot resolve everything within your turns, summarize what was done and escalate what remains to a human agent.
"""


def load_all_context() -> str:
    """Assemble the full system prompt from policies + knowledge base + orchestration rules."""
    policies = load_policies()
    knowledge = load_knowledge_base()
    return policies + "\n\n===\n\n" + knowledge + ORCHESTRATION_INSTRUCTIONS


async def run_orchestrated_agent(ticket_path: str):
    """Run the agent with Claude Agent SDK orchestration."""

    # Read the ticket
    with open(ticket_path, "r") as f:
        ticket_content = f.read()

    # Load context
    context = load_all_context()

    print(f"\nINPUT TICKET:\n{ticket_content}")
    print("-" * 60)
    print(f"\nAGENT WORKING (max {MAX_TURNS} turns)...\n")

    # Configure the Agent SDK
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
        allowed_tools=[],  # No built-in tools — only MCP tools from shopharness
        permission_mode="bypassPermissions",  # Non-interactive for workshop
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
                        # Truncate long results for readability
                        preview = content[:200] + "..." if len(content) > 200 else content
                        print(f"[turn {turn}/{MAX_TURNS}] Result: {preview}\n")
                    elif isinstance(block, TextBlock):
                        print(f"[turn {turn}/{MAX_TURNS}] Agent: {block.text}\n")

            elif isinstance(message, ResultMessage):
                final_result = message

    except Exception as e:
        print(f"\n[error] Agent failed: {e}")
        print("[error] Falling back to no-tools mode.\n")
        # Minimal fallback without tools
        from anthropic import Anthropic
        client = Anthropic()
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            system=context,
            messages=[{"role": "user", "content": f"Handle this customer support ticket:\n\n{ticket_content}"}],
        )
        for block in response.content:
            if hasattr(block, "text"):
                print(f"AGENT RESPONSE:\n\n{block.text}")
        return

    # Print final result
    if final_result:
        print("-" * 60)
        if final_result.stop_reason == "max_turns":
            print(f"\n[max turns reached] Agent used all {MAX_TURNS} turns without completing.")
            print("Escalating remaining issues to human reviewer.\n")
        print(f"AGENT RESPONSE:\n\n{final_result.result}")
        print(f"\n[stats] Turns used: {turn} / {MAX_TURNS}")
        print(f"[stats] Stop reason: {final_result.stop_reason}")
        if final_result.total_cost_usd:
            print(f"[stats] Cost: ${final_result.total_cost_usd:.4f}")


def main():
    if len(sys.argv) < 2:
        print("Usage: uv run python steps/03-orchestration/agent.py <ticket-file>")
        print("Example: uv run python steps/03-orchestration/agent.py tickets/ticket-02-small-refund.md")
        sys.exit(1)

    ticket_path = sys.argv[1]

    if not os.path.exists(ticket_path):
        print(f"Error: ticket file not found: {ticket_path}")
        sys.exit(1)

    print("=" * 60)
    print("ORCHESTRATED AGENT (step 03)")
    print("=" * 60)

    # Show configuration
    policies = load_policies()
    knowledge = load_knowledge_base()
    context = load_all_context()

    policy_dir = CONTEXT_DIR / "policies"
    kb_dir = CONTEXT_DIR / "knowledge-base"
    policy_files = list(policy_dir.glob("*.md")) if policy_dir.exists() else []
    kb_files = list(kb_dir.glob("*.md")) if kb_dir.exists() else []

    print(f"\nPOLICIES ({len(policies):,} chars):")
    for f in policy_files:
        print(f"  {f.name}")

    print(f"\nKNOWLEDGE BASE ({len(knowledge):,} chars):")
    for f in kb_files:
        print(f"  {f.name}")

    print(f"\nTotal context: {len(context):,} characters")
    print(f"Max turns: {MAX_TURNS}")
    print(f"MCP server: {SERVER_PATH}")

    # Run the async agent
    asyncio.run(run_orchestrated_agent(ticket_path))

    print("\n" + "=" * 60)
    print("COMPARE WITH STEP 02:")
    print("=" * 60)
    print("""
Run the same ticket against step 02 to see the difference:
  uv run python steps/02-tool-access/agent.py tickets/ticket-04-angry-multi.md

What should be different:
  - Agent has a turn limit (does not loop forever)
  - Agent adapts tool usage to ticket complexity
  - Multi-issue tickets use more turns than simple ones
  - If the agent runs out of turns, it escalates gracefully

What is still missing:
  - No guardrails (policies are in the prompt but not enforced)
  - No memory (agent does not know this customer's history)
  - No cost controls, no observability, no sandbox

Next step: steps/04-guardrails/README.md
""")


if __name__ == "__main__":
    main()
