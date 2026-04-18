"""Clear memories for a customer.

Usage:
    uv run python steps/05-memory/clear-memories.py CUST-142
"""

import sys
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

sys.path.insert(0, str(Path(__file__).parent))
from memory import clear_memories


def main():
    if len(sys.argv) < 2:
        print("Usage: uv run python steps/05-memory/clear-memories.py <customer-id>")
        print("Example: uv run python steps/05-memory/clear-memories.py CUST-142")
        sys.exit(1)

    customer_id = sys.argv[1]
    clear_memories(customer_id)
    print(f"Memories cleared for {customer_id}")


if __name__ == "__main__":
    main()
