"""
Clear Mem0 memories for a customer or all customers.

Usage:
    uv run python steps/05-memory/clear_memories.py CUST-142
    uv run python steps/05-memory/clear_memories.py --all
"""

import sys
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

sys.path.insert(0, str(Path(__file__).parent))
from memory import clear_memories, list_all_memories, _get_memory


def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  uv run python steps/05-memory/clear_memories.py CUST-142")
        print("  uv run python steps/05-memory/clear_memories.py --all")
        sys.exit(1)

    if sys.argv[1] == "--all":
        m = _get_memory()
        m.reset()
        print("All memories cleared.")
    else:
        customer_id = sys.argv[1]
        mems = list_all_memories(customer_id)
        clear_memories(customer_id)
        print(f"Cleared {len(mems)} memories for {customer_id}.")


if __name__ == "__main__":
    main()
