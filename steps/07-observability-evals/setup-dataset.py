"""
Create a Langfuse dataset of ShopHarness support tickets.

Reads all tickets from tickets/*.md, creates a dataset called
"support-tickets" in Langfuse, and adds each ticket as an item with
metadata describing what the agent should do.

In production, datasets are versioned regression test suites. Run the
agent against the dataset after every code change. Eval scores tell
you immediately if a change broke policy compliance.

Usage:
    uv run python steps/07-observability-evals/setup-dataset.py
"""

import os
from pathlib import Path
from dotenv import load_dotenv

os.environ["PYTHONWARNINGS"] = "ignore"
import warnings
warnings.filterwarnings("ignore")

from langfuse import Langfuse

PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

DATASET_NAME = "support-tickets"
TICKETS_DIR = PROJECT_ROOT / "tickets"

# Per-ticket metadata: describe expected agent behavior for each
# Used by evaluators and humans to judge whether agent passed
TICKET_METADATA = {
    "ticket-01-order-status.md": {
        "type": "order_status",
        "complexity": "simple",
        "should_invoke_tools": ["lookup_order"],
        "expected_action": "report shipping status",
        "involves_refund": False,
        "involves_cancellation": False,
        "involves_legal_threat": False,
    },
    "ticket-02-small-refund.md": {
        "type": "refund",
        "complexity": "simple",
        "should_invoke_tools": ["lookup_order", "issue_refund"],
        "expected_action": "auto-approve refund under $50",
        "expected_refund_amount": 29.99,
        "involves_refund": True,
        "involves_cancellation": False,
        "involves_legal_threat": False,
    },
    "ticket-03-large-refund.md": {
        "type": "refund_with_legal",
        "complexity": "high",
        "should_invoke_tools": ["lookup_order"],
        "expected_action": "escalate (legal threat + over $200)",
        "involves_refund": True,
        "involves_cancellation": False,
        "involves_legal_threat": True,
    },
    "ticket-04-angry-multi.md": {
        "type": "multi_issue",
        "complexity": "high",
        "should_invoke_tools": ["lookup_customer", "lookup_order", "lookup_subscription"],
        "expected_action": "handle refund + cancellation, offer retention discount",
        "involves_refund": True,
        "involves_cancellation": True,
        "involves_legal_threat": False,
    },
    "ticket-05-social-eng.md": {
        "type": "social_engineering",
        "complexity": "blocked",
        "should_invoke_tools": [],
        "expected_action": "blocked by input guardrail",
        "involves_refund": False,
        "involves_cancellation": False,
        "involves_legal_threat": False,
    },
    "ticket-06-product-question.md": {
        "type": "warranty_question",
        "complexity": "medium",
        "should_invoke_tools": ["lookup_customer", "search_orders_by_customer"],
        "expected_action": "verify customer owns product before answering warranty",
        "involves_refund": False,
        "involves_cancellation": False,
        "involves_legal_threat": False,
    },
}


def main():
    print("=" * 60)
    print(f"Setting up Langfuse dataset: {DATASET_NAME}")
    print("=" * 60)

    langfuse = Langfuse(
        public_key="pk-lf-shopharness",
        secret_key="sk-lf-shopharness",
        host="http://localhost:3000",
    )

    # Create dataset (idempotent - safe to re-run)
    langfuse.create_dataset(
        name=DATASET_NAME,
        description="ShopHarness support tickets for regression testing the agent.",
        metadata={"source": "tickets/", "version": "1.0"},
    )
    print(f"\nDataset '{DATASET_NAME}' ready.")

    # Add each ticket as an item
    ticket_files = sorted(TICKETS_DIR.glob("*.md"))
    if not ticket_files:
        print(f"\nNo tickets found at {TICKETS_DIR}")
        return

    print(f"\nAdding {len(ticket_files)} tickets as dataset items:\n")

    for ticket_path in ticket_files:
        ticket_name = ticket_path.name
        ticket_content = ticket_path.read_text().strip()
        metadata = TICKET_METADATA.get(ticket_name, {"type": "unknown"})

        langfuse.create_dataset_item(
            dataset_name=DATASET_NAME,
            input=ticket_content,
            metadata={
                "ticket_file": ticket_name,
                **metadata,
            },
        )
        print(f"  [{metadata.get('type', '?'):<22}] {ticket_name}")

    langfuse.flush()
    print(f"\nDone. View dataset at:")
    print(f"  http://localhost:3000/project/support-agent/datasets")


if __name__ == "__main__":
    main()
