"""List all memories for a customer.

Usage:
    uv run python steps/05-memory/list-memories.py CUST-142
    uv run python steps/05-memory/list-memories.py          # lists all customers
"""

import sys
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

sys.path.insert(0, str(Path(__file__).parent))
from memory import list_all_memories


def main():
    if len(sys.argv) > 1:
        customer_id = sys.argv[1]
        memories = list_all_memories(customer_id)
        if not memories:
            print(f"No memories for {customer_id}")
            return
        print(f"Memories for {customer_id} ({len(memories)}):\n")
        for m in memories:
            print(f"  - {m['memory']}")
    else:
        # List memories for known customers from seed data
        known_customers = ["CUST-142", "CUST-287", "CUST-103", "CUST-419", "CUST-556"]
        total = 0
        for cid in known_customers:
            memories = list_all_memories(cid)
            if memories:
                print(f"{cid} ({len(memories)} memories):")
                for m in memories:
                    print(f"  - {m['memory']}")
                print()
                total += len(memories)
        if total == 0:
            print("No memories stored for any customer")


if __name__ == "__main__":
    main()
