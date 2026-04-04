"""
02-tool-access: Agent with MCP tool access.

What changed from 01-context-engineering:
- Agent spawns an MCP server that exposes the ShopHarness database
- Agent can look up real orders, customers, and subscriptions
- Agent can issue refunds and cancel subscriptions (with permission limits)
- Minimal tool loop: send message, execute tool calls, repeat until done

What this demonstrates:
- The agent now works with real data instead of guessing
- The MCP server enforces a hard permission limit on refunds
- Tool descriptions are context engineering for tools
- Errors from the tool layer are structured and informative

What is still missing:
- No orchestration (simple loop, no max_turns, no parallel tools)
- No guardrails (prompt policies can still be overridden)
- No memory, no cost controls, no observability, no sandbox

Usage:
    uv run python steps/02-tool-access/agent.py tickets/ticket-02-small-refund.md
"""

import sys
import os
import json
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from anthropic import Anthropic
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Load .env from project root
PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# Context files live in step 01 (no duplication)
CONTEXT_DIR = Path(__file__).parent.parent / "01-context-engineering"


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


def load_all_context() -> str:
    """Assemble the full system prompt from policies + knowledge base."""
    return load_policies() + "\n\n===\n\n" + load_knowledge_base()


def mcp_tools_to_anthropic_tools(mcp_tools) -> list[dict]:
    """Convert MCP tool definitions to Anthropic API tool format."""
    anthropic_tools = []
    for tool in mcp_tools:
        anthropic_tools.append({
            "name": tool.name,
            "description": tool.description or "",
            "input_schema": tool.inputSchema,
        })
    return anthropic_tools


async def run_agent_with_tools(ticket_content: str, context: str, session):
    """Run the tool loop against an active MCP session."""

    # Discover tools
    tools_result = await session.list_tools()
    tools = mcp_tools_to_anthropic_tools(tools_result.tools)

    print(f"\nTOOLS AVAILABLE ({len(tools)}):")
    for t in tools:
        print(f"  {t['name']}")

    return await run_agent_loop(ticket_content, context, tools, session)


async def run_agent_loop(ticket_content: str, context: str, tools: list, session=None):
    """Minimal tool loop. Works with or without an MCP session."""

    client = Anthropic()
    messages = [
        {
            "role": "user",
            "content": f"Handle this customer support ticket:\n\n{ticket_content}",
        }
    ]

    print(f"\nINPUT TICKET:\n{ticket_content}")
    print("-" * 60)
    print("\nAGENT WORKING...\n")

    while True:
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            system=context,
            tools=tools if tools else None,
            messages=messages,
        )

        # Process response blocks
        tool_results = []
        text_output = []

        for block in response.content:
            if block.type == "text":
                text_output.append(block.text)
            elif block.type == "tool_use" and session:
                print(f"[tool call] {block.name}({json.dumps(block.input)})")

                # Call the MCP server
                result = await session.call_tool(
                    block.name, arguments=block.input
                )
                result_text = result.content[0].text if result.content else "No result"

                print(f"[tool result] {result_text}\n")

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result_text,
                })

        # If there were tool calls, send results back and continue
        if tool_results:
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})
            continue

        # No tool calls — we have the final response
        if text_output:
            print("AGENT RESPONSE:\n")
            print("\n".join(text_output))
        break


async def run_tool_agent(ticket_path: str):
    """Run the agent with MCP tool access."""

    # Read the ticket
    with open(ticket_path, "r") as f:
        ticket_content = f.read()

    # Load context
    context = load_all_context()

    # Spawn MCP server (with graceful fallback if server is unavailable)
    server_path = Path(__file__).parent / "server.py"
    params = StdioServerParameters(
        command="uv",
        args=["run", "python", str(server_path)],
    )

    try:
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                await run_agent_with_tools(ticket_content, context, session)
    except Exception as e:
        print(f"\n[warning] MCP server unavailable: {e}")
        print("[warning] Falling back to no-tools mode (like step 01)\n")
        await run_agent_loop(ticket_content, context, tools=[])


def main():
    if len(sys.argv) < 2:
        print("Usage: uv run python steps/02-tool-access/agent.py <ticket-file>")
        print("Example: uv run python steps/02-tool-access/agent.py tickets/ticket-02-small-refund.md")
        sys.exit(1)

    ticket_path = sys.argv[1]

    if not os.path.exists(ticket_path):
        print(f"Error: ticket file not found: {ticket_path}")
        sys.exit(1)

    print("=" * 60)
    print("TOOL ACCESS AGENT (step 02)")
    print("=" * 60)

    # Show what context was loaded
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

    # Run the async agent
    asyncio.run(run_tool_agent(ticket_path))

    print("\n" + "=" * 60)
    print("COMPARE WITH STEP 01:")
    print("=" * 60)
    print("""
Run the same ticket against step 01 to see the difference:
  uv run python steps/01-context-engineering/agent.py tickets/ticket-02-small-refund.md

What should be different:
  - Agent looked up the REAL order in the database (not guessing)
  - Refund was processed through the MCP server (not just described)
  - If the refund exceeded the limit, MCP blocked it

What is still missing:
  - No orchestration (simple loop, no max_turns, no retry logic)
  - No guardrails (policies are in the prompt but not enforced)
  - No memory, no cost controls, no observability, no sandbox

Next step: steps/03-orchestration/README.md
""")


if __name__ == "__main__":
    main()
