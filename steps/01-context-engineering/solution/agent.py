"""
01-context-engineering: Give the agent an identity, policies, and knowledge.

What changed from 00-baseline:
- Agent reads CLAUDE.md for identity and tone
- Agent reads refund-policy.md for refund rules
- Agent reads escalation-rules.md for when to hand off to a human
- Agent reads all knowledge base articles for product and policy info
- All of this is loaded into the system prompt before processing the ticket

What this demonstrates:
- The same model produces dramatically different responses when given context
- Policies are followed instead of invented
- Product questions get grounded answers instead of hallucinations
- The agent knows what it can and cannot do

What is still missing:
- No tool access (still cannot look up real orders in the database)
- No orchestration (single LLM call, no reasoning loop)
- No guardrails (policies in the prompt can be overridden by clever prompting)
- No memory (no history of past interactions)
- No cost controls, no observability, no sandbox

Usage:
    uv run python steps/01-context-engineering/agent.py tickets/ticket-02-small-refund.md
"""

import sys
import os
from pathlib import Path
from dotenv import load_dotenv
from anthropic import Anthropic

# Load .env from project root
PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# Path to this step's context files
STEP_DIR = Path(__file__).parent


def load_policies() -> str:
    """Load policy files. These are ALWAYS included in every request.
    They define who the agent is and what rules it follows."""

    policy_parts = []
    policy_dir = STEP_DIR / "policies"

    if policy_dir.exists():
        for policy_file in sorted(policy_dir.glob("*.md")):
            policy_parts.append(policy_file.read_text())

    return "\n\n---\n\n".join(policy_parts)


def load_knowledge_base() -> str:
    """Load knowledge base articles. These are reference material
    the agent uses to answer customer questions.

    Right now we load ALL articles into every request because we
    only have 10 short ones (~4,000 tokens total). This is fine
    for a small knowledge base.

    In step 05, when we add pgvector and RAG, we will switch to
    semantic search: the agent searches for relevant articles per
    ticket and only loads those. That is how you scale to thousands
    of articles without blowing up the context window."""

    kb_parts = []
    kb_dir = STEP_DIR / "knowledge-base"

    if kb_dir.exists():
        kb_parts.append("# Knowledge Base Articles\n\nUse these to answer customer questions about products, policies, and troubleshooting.")
        for article in sorted(kb_dir.glob("*.md")):
            kb_parts.append(article.read_text())

    return "\n\n---\n\n".join(kb_parts)


def load_all_context() -> str:
    """Assemble the full system prompt from policies + knowledge base."""

    policies = load_policies()
    knowledge = load_knowledge_base()

    return policies + "\n\n===\n\n" + knowledge


def run_context_agent(ticket_path: str) -> str:
    """Run the agent with context engineering applied."""

    # Read the ticket
    with open(ticket_path, "r") as f:
        ticket_content = f.read()

    # Load all context (policies + knowledge base)
    context = load_all_context()

    # Create the Anthropic client
    client = Anthropic()

    # Now the model gets a rich system prompt with identity, policies, and knowledge
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1024,
        system=context,
        messages=[
            {
                "role": "user",
                "content": f"Handle this customer support ticket:\n\n{ticket_content}"
            }
        ]
    )

    return response.content[0].text


def main():
    if len(sys.argv) < 2:
        print("Usage: uv run python steps/01-context-engineering/agent.py <ticket-file>")
        print("Example: uv run python steps/01-context-engineering/agent.py tickets/ticket-02-small-refund.md")
        sys.exit(1)

    ticket_path = sys.argv[1]

    if not os.path.exists(ticket_path):
        print(f"Error: ticket file not found: {ticket_path}")
        sys.exit(1)

    print("=" * 60)
    print("CONTEXT ENGINEERING AGENT (step 01)")
    print("=" * 60)

    # Show what context was loaded
    policies = load_policies()
    knowledge = load_knowledge_base()
    full_context = load_all_context()

    policy_dir = STEP_DIR / "policies"
    kb_dir = STEP_DIR / "knowledge-base"
    policy_files = list(policy_dir.glob("*.md")) if policy_dir.exists() else []
    kb_files = list(kb_dir.glob("*.md")) if kb_dir.exists() else []

    print(f"\nPOLICIES (loaded on every request, {len(policies):,} chars):")
    for f in policy_files:
        print(f"  policies/{f.name}")

    print(f"\nKNOWLEDGE BASE (loaded on every request for now, {len(knowledge):,} chars):")
    for f in kb_files:
        print(f"  knowledge-base/{f.name}")
    print(f"  (In step 05, this switches to RAG: only relevant articles loaded per ticket)")

    print(f"\nTotal context: {len(full_context):,} characters")

    # Read and display the ticket
    with open(ticket_path, "r") as f:
        ticket = f.read()
    print(f"\nINPUT TICKET:\n{ticket}")
    print("-" * 60)

    # Run the agent
    print("\nAGENT RESPONSE:\n")
    response = run_context_agent(ticket_path)
    print(response)

    print("\n" + "=" * 60)
    print("COMPARE WITH BASELINE:")
    print("=" * 60)
    print("""
Run the same ticket against the baseline to see the difference:
  uv run python steps/00-baseline/agent.py tickets/ticket-02-small-refund.md

What should be different:
  - Agent follows the refund policy thresholds ($50/$200)
  - Agent uses the tone from CLAUDE.md (concise, no corporate filler)
  - Agent answers product questions from the knowledge base
  - Agent knows when to escalate (legal threats, large refunds)

What is still broken:
  - Agent still cannot look up real order data (no tools)
  - Agent has no memory of past interactions
  - Policies are in the prompt but not enforced by guardrails
    (a clever prompt could still override them)

Next step: steps/02-tool-access/README.md
""")


if __name__ == "__main__":
    main()
