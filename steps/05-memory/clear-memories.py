"""Clear memories for a customer or all customers.

Usage:
    uv run python steps/05-memory/clear-memories.py CUST-142
    uv run python steps/05-memory/clear-memories.py --all
"""

import sys
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

sys.path.insert(0, str(Path(__file__).parent))
from memory import clear_memories

KNOWN_CUSTOMERS = ["CUST-142", "CUST-287", "CUST-103", "CUST-419", "CUST-556"]


def main():
    if len(sys.argv) < 2:
        print("Usage: uv run python steps/05-memory/clear-memories.py <customer-id>")
        print("       uv run python steps/05-memory/clear-memories.py --all")
        sys.exit(1)

    if sys.argv[1] == "--all":
        for cid in KNOWN_CUSTOMERS:
            clear_memories(cid)
            print(f"  Cleared {cid}")
        print("All memories cleared")
    else:
        customer_id = sys.argv[1]
        clear_memories(customer_id)
        print(f"Memories cleared for {customer_id}")


if __name__ == "__main__":
    main()
