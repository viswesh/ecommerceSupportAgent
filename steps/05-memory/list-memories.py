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
from memory import list_all_memories, _get_memory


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
        # List all memories across all customers
        mem = _get_memory()
        result = mem.get_all()
        memories = result.get("results", []) if result else []
        if not memories:
            print("No memories stored")
            return
        print(f"All memories ({len(memories)}):\n")
        for m in memories:
            user = m.get("user_id", "unknown")
            print(f"  [{user}] {m['memory']}")


if __name__ == "__main__":
    main()
