"""
List stored memories for a customer.

Usage:
    uv run python steps/05-memory/list-memories.py CUST-142
    uv run python steps/05-memory/list-memories.py              # lists all customers with memories
"""

import sys
import logging
from pathlib import Path

# Suppress pool shutdown warnings
logging.getLogger("psycopg.pool").setLevel(logging.CRITICAL)
logging.getLogger("neo4j").setLevel(logging.CRITICAL)

sys.path.insert(0, str(Path(__file__).parent))
from memory import _get_memory


def list_for_customer(customer_id: str):
    m = _get_memory()
    result = m.get_all(user_id=customer_id)
    memories = result.get("results", []) if result else []

    if not memories:
        print(f"No memories found for {customer_id}")
        return

    print(f"\nMemories for {customer_id} ({len(memories)} total):\n")
    for i, mem in enumerate(memories, 1):
        print(f"  {i}. {mem['memory']}")
        if mem.get("created_at"):
            print(f"     Created: {mem['created_at']}")
        print()


def list_all_customers():
    """Check known customers from the seed data."""
    customer_ids = ["CUST-142", "CUST-287", "CUST-103", "CUST-419", "CUST-556"]
    m = _get_memory()

    found_any = False
    for cid in customer_ids:
        result = m.get_all(user_id=cid)
        memories = result.get("results", []) if result else []
        if memories:
            found_any = True
            print(f"\n{cid} ({len(memories)} memories):")
            for mem in memories:
                print(f"  - {mem['memory']}")

    if not found_any:
        print("No memories stored for any customer yet.")
        print("Run the agent on a ticket first to create some:")
        print("  uv run python steps/05-memory/agent.py tickets/ticket-02-small-refund.md")


if __name__ == "__main__":
    print("=" * 60)
    print("MEM0 MEMORY VIEWER")
    print("=" * 60)

    if len(sys.argv) > 1:
        list_for_customer(sys.argv[1])
    else:
        list_all_customers()
