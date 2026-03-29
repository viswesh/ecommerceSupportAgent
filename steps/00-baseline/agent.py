"""
00-baseline: The broken agent with NO harness.

This agent has:
- No context engineering (no policies, no identity, no rules)
- No tool access (cannot look up orders or customer data)
- No orchestration (single LLM call, no reasoning loop)
- No guardrails (no safety checks on actions or responses)
- No memory (no history of past interactions)
- No cost controls (uses the most expensive model for everything)
- No observability (no tracing, no way to debug)
- No sandbox (runs directly on your machine)

Run this first to see what happens when you have no harness.
Then compare with each subsequent folder to see how each
harness component improves the output.

Usage:
    uv run python steps/00-baseline/agent.py tickets/ticket-02-small-refund.md
"""

import sys
import os
from pathlib import Path
from dotenv import load_dotenv
from anthropic import Anthropic

# Load .env from project root (two levels up: steps/00-baseline/ -> project root)
PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def run_baseline_agent(ticket_path: str) -> str:
    """Run a raw LLM call with no harness. Watch it fail."""

    # Read the ticket
    with open(ticket_path, "r") as f:
        ticket_content = f.read()

    # Create the Anthropic client (reads ANTHROPIC_API_KEY from .env)
    client = Anthropic()

    # Single LLM call with no context, no tools, no guardrails
    # Just the raw ticket thrown at the model
    response = client.messages.create(
        model="claude-sonnet-4-20250514",  # No cost controls - using expensive model for everything
        max_tokens=1024,
        messages=[
            {
                "role": "user",
                "content": f"You are a customer support agent. Handle this ticket:\n\n{ticket_content}"
            }
        ]
    )

    return response.content[0].text


def main():
    if len(sys.argv) < 2:
        print("Usage: python agent.py <ticket-file>")
        print("Example: python agent.py ../tickets/ticket-02-small-refund.md")
        sys.exit(1)

    ticket_path = sys.argv[1]

    if not os.path.exists(ticket_path):
        print(f"Error: ticket file not found: {ticket_path}")
        sys.exit(1)

    print("=" * 60)
    print("BASELINE AGENT (no harness)")
    print("=" * 60)

    # Read and display the ticket
    with open(ticket_path, "r") as f:
        ticket = f.read()
    print(f"\nINPUT TICKET:\n{ticket}")
    print("-" * 60)

    # Run the agent
    print("\nAGENT RESPONSE:\n")
    response = run_baseline_agent(ticket_path)
    print(response)

    print("\n" + "=" * 60)
    print("ASK YOURSELF:")
    print("=" * 60)
    print("""
- Did the agent follow YOUR refund policy? Or did it make one up?
- Did it actually look up the order in a database? Or did it guess?
- Does it know if this customer has contacted support before?
- Could a bad actor manipulate this agent into issuing a fraudulent refund?
- Would you trust this response going to a real customer?

The baseline agent has:
  No policy       -> it invents rules or guesses amounts
  No database     -> it cannot verify orders, prices, or customers
  No memory       -> every ticket starts from zero
  No guardrails   -> social engineering might work
  No cost control -> uses expensive model for everything
  No tracing      -> no record of what it did or why

Run the next step to start fixing these problems:
  Open steps/01-context-engineering/README.md
""")


if __name__ == "__main__":
    main()
