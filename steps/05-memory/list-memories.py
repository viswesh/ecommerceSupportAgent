"""
List or clear stored memories.

Usage:
    uv run python steps/05-memory/list-memories.py              # list all customers with memories
    uv run python steps/05-memory/list-memories.py CUST-142     # list memories for one customer
    uv run python steps/05-memory/list-memories.py --clear          # clear ALL memories
    uv run python steps/05-memory/list-memories.py --clear CUST-142 # clear one customer's memories
"""

import sys
import logging
from pathlib import Path

# Suppress pool shutdown warnings
logging.getLogger("psycopg.pool").setLevel(logging.CRITICAL)
logging.getLogger("neo4j").setLevel(logging.CRITICAL)

sys.path.insert(0, str(Path(__file__).parent))
from memory import _get_memory, clear_memories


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
    m = _get_memory()

    found_any = False
    for cid in CUSTOMER_IDS:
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


CUSTOMER_IDS = ["CUST-142", "CUST-287", "CUST-103", "CUST-419", "CUST-556"]


def clear_one(customer_id: str):
    clear_memories(customer_id)
    print(f"Cleared memories for {customer_id}")


def clear_all():
    for cid in CUSTOMER_IDS:
        clear_memories(cid)
    print(f"Cleared memories for all {len(CUSTOMER_IDS)} customers")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--clear"]
    is_clear = "--clear" in sys.argv

    if is_clear:
        print("=" * 60)
        print("MEM0 MEMORY CLEAR")
        print("=" * 60)
        if args:
            clear_one(args[0])
        else:
            clear_all()
    else:
        print("=" * 60)
        print("MEM0 MEMORY VIEWER")
        print("=" * 60)
        if args:
            list_for_customer(args[0])
        else:
            list_all_customers()
