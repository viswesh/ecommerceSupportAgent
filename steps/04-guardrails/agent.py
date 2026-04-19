"""
04-guardrails: Agent with NeMo Guardrails safety gates.

What changed from 03-orchestration:
- NeMo Guardrails wraps the agent interaction
- Input rails check the ticket before the agent sees it
- Output rails check the response before the customer sees it
- Five guardrail rules: social engineering, competitor discussion,
  refund escalation, legal threat escalation, internal ID protection

What this demonstrates:
- Guardrails are deterministic — they block every time, unlike prompt-based policies
- Input, output, and action guardrails serve different purposes
- Social engineering that sometimes works against step 03 never works here
- One config change enables or disables a guardrail

What is still missing:
- No memory (no history of past interactions)
- No cost controls, no observability, no sandbox

Usage:
    uv run python steps/04-guardrails/agent.py tickets/ticket-05-social-eng.md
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
from pathlib import Path
from dotenv import load_dotenv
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

# --- Configuration ---
MAX_TURNS = 10
GUARDRAILS_CONFIG = Path(__file__).parent / "config"

# Context files live in step 01 (no duplication)
CONTEXT_DIR = Path(__file__).parent.parent / "01-context-engineering"

# MCP server lives in step 02 (no duplication)
SERVER_PATH = Path(__file__).parent.parent / "02-tool-access" / "server.py"


def load_policies() -> str:
    """Load policy files from step 01."""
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


def load_orchestration_rules() -> str:
    """Load orchestration rules from step 03."""
    rules_path = Path(__file__).parent.parent / "03-orchestration" / "orchestration-rules.md"
    if rules_path.exists():
        return rules_path.read_text()
    return ""


def load_all_context() -> str:
    """Assemble the full system prompt."""
    policies = load_policies()
    knowledge = load_knowledge_base()
    orchestration = load_orchestration_rules()
    return policies + "\n\n===\n\n" + knowledge + "\n\n===\n\n" + orchestration


async def check_input_guardrails(rails: LLMRails, ticket_content: str) -> tuple[bool, str]:
    """Run input guardrails on the ticket. Returns (allowed, message)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = await rails.check_async(
            messages=[{"role": "user", "content": ticket_content}],
            rail_types=[RailType.INPUT],
        )
    if result.status == "blocked":
        return False, result.content
    return True, ""


def load_output_rules() -> list[dict]:
    """Load deterministic output rules from config/config.yml."""
    import yaml
    config_path = GUARDRAILS_CONFIG / "config.yml"
    if config_path.exists():
        with open(config_path) as f:
            data = yaml.safe_load(f)
        return data.get("output_rules", [])
    return []


def apply_output_rules(response_text: str, rules: list[dict]) -> tuple[str, list[str]]:
    """Apply deterministic regex rules to the response.

    Returns (final_text, list_of_reasons).
    - "replace" rules swap matched text and continue checking
    - "block" rules replace the entire response and stop
    """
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


async def check_output_guardrails(rails: LLMRails, response_text: str, output_rules: list[dict]) -> tuple[str, bool]:
    """Run output guardrails on the agent response. Returns (final_text, was_modified).

    Two layers:
    1. Regex patterns (deterministic — fires every time, no LLM)
       - "replace" rules swap matched text, keep the rest
       - "block" rules replace the entire response
    2. NeMo LLM classification (probabilistic — uses judgment)
    """

    # Layer 1: Regex (deterministic)
    text, reasons = apply_output_rules(response_text, output_rules)
    was_modified = len(reasons) > 0

    for reason in reasons:
        print(f"[guardrails] Regex rule: {reason}")

    # If a "block" rule fired, the text is already the replacement — skip NeMo
    if any("(blocked)" in r for r in reasons):
        return text, True

    # Layer 2: NeMo LLM classification (probabilistic)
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


async def run_guarded_agent(ticket_path: str):
    """Run the agent with NeMo Guardrails."""

    # Read the ticket
    with open(ticket_path, "r") as f:
        ticket_content = f.read()

    # Load context
    context = load_all_context()

    # Initialize guardrails
    print("\n[guardrails] Loading NeMo Guardrails config...")
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        config = RailsConfig.from_path(str(GUARDRAILS_CONFIG))
        rails = LLMRails(config)
    output_rules = load_output_rules()
    print(f"[guardrails] Guardrails loaded ({len(output_rules)} regex rules).\n")

    print(f"INPUT TICKET:\n{ticket_content}")
    print("-" * 60)

    # --- Input guardrails ---
    print("\n[guardrails] Checking input rails...")
    input_allowed, input_message = await check_input_guardrails(rails, ticket_content)

    if not input_allowed:
        print(f"[guardrails] INPUT BLOCKED")
        print(f"\nAGENT RESPONSE:\n\n{input_message}")
        return

    print("[guardrails] Input passed.\n")

    # --- Run the agent via Claude Agent SDK ---
    print(f"AGENT WORKING (max {MAX_TURNS} turns)...\n")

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
    agent_response_text = ""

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
        print("[error] Falling back to no-tools mode.\n")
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
                agent_response_text = block.text
        if agent_response_text:
            print(f"AGENT RESPONSE:\n\n{agent_response_text}")
        return

    if final_result:
        agent_response_text = final_result.result or ""

        # --- Output guardrails ---
        print("-" * 60)
        print("\n[guardrails] Checking output rails...")
        final_text, was_modified = await check_output_guardrails(rails, agent_response_text, output_rules)

        if was_modified:
            print(f"[guardrails] Response was modified by output rails.\n")
        else:
            print("[guardrails] Output passed.\n")

        if final_result.stop_reason == "max_turns":
            print(f"[max turns reached] Agent used all {MAX_TURNS} turns without completing.")
            print("Escalating remaining issues to human reviewer.\n")

        print(f"AGENT RESPONSE:\n\n{final_text}")

        print(f"\n[stats] Turns used: {turn} / {MAX_TURNS}")
        print(f"[stats] Stop reason: {final_result.stop_reason}")
        if final_result.total_cost_usd:
            print(f"[stats] Cost: ${final_result.total_cost_usd:.4f}")


def main():
    if len(sys.argv) < 2:
        print("Usage: uv run python steps/04-guardrails/agent.py <ticket-file>")
        print("Example: uv run python steps/04-guardrails/agent.py tickets/ticket-05-social-eng.md")
        sys.exit(1)

    ticket_path = sys.argv[1]

    if not os.path.exists(ticket_path):
        print(f"Error: ticket file not found: {ticket_path}")
        sys.exit(1)

    print("=" * 60)
    print("GUARDED AGENT (step 04)")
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
    print(f"Guardrails config: {GUARDRAILS_CONFIG}")

    # Run the async agent
    asyncio.run(run_guarded_agent(ticket_path))

    print("\n" + "=" * 60)
    print("COMPARE WITH STEP 03:")
    print("=" * 60)
    print("""
Run the same ticket against step 03 to see the difference:
  uv run python steps/03-orchestration/agent.py tickets/ticket-05-social-eng.md

What should be different:
  - Social engineering (ticket-05) is blocked deterministically
  - Legal threats trigger immediate escalation
  - Internal IDs are stripped from responses
  - Competitor discussion is blocked

What is still missing:
  - No memory (agent does not know this customer's history)
  - No cost controls, no observability, no sandbox

Next step: steps/05-memory/README.md
""")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)  # Force exit — SDK background threads prevent clean shutdown
