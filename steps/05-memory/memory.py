"""
Memory module: store and recall conversation memories using Mem0.

Mem0 stores memories in two places:
- pgvector: embedding-based search (semantic similarity)
- Neo4j: entity relationships (customer -> ordered -> product)
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from mem0 import Memory

# Load .env from project root
PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# Lazy-initialized memory instance
_memory = None


def _get_memory() -> Memory:
    """Initialize Mem0 with pgvector + Neo4j + OpenAI embeddings via proxy."""
    global _memory
    if _memory is not None:
        return _memory

    base_url = os.environ.get("ANTHROPIC_BASE_URL", "")
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    config = {
        "vector_store": {
            "provider": "pgvector",
            "config": {
                "host": "localhost",
                "port": 5434,
                "dbname": "mem0",
                "user": "mem0",
                "password": "mem0",
                "collection_name": "memories",
            },
        },
        # Graph store (Neo4j) is available but disabled by default.
        # Mem0's graph entity extraction uses tool_choice in a format
        # some LLM proxies don't support. Enable this if using the
        # Anthropic API directly (not through a proxy):
        #
        # "graph_store": {
        #     "provider": "neo4j",
        #     "config": {
        #         "url": "bolt://localhost:7687",
        #         "username": "neo4j",
        #         "password": "shopharness",
        #     },
        # },
        "embedder": {
            "provider": "openai",
            "config": {
                "model": "text-embedding-3-small",
                "openai_base_url": base_url.rstrip("/") + "/v1" if base_url else None,
                "api_key": api_key,
            },
        },
        "llm": {
            "provider": "anthropic",
            "config": {
                "model": "claude-sonnet-4-20250514",
                "anthropic_base_url": base_url if base_url else None,
                "api_key": api_key,
            },
        },
    }

    _memory = Memory.from_config(config)
    return _memory


def recall_memories(customer_id: str, ticket_content: str) -> str:
    """Search for memories related to this customer and ticket.

    Returns a formatted string ready to include in the system prompt,
    or an empty string if no memories found.
    """
    m = _get_memory()

    results = m.search(
        query=ticket_content,
        user_id=customer_id,
        limit=5,
    )

    if not results or not results.get("results"):
        return ""

    memories = results["results"]
    parts = [f"# Customer Memory ({len(memories)} recalled)\n"]
    parts.append("Previous interactions with this customer:\n")
    for mem in memories:
        parts.append(f"- {mem['memory']}")

    return "\n".join(parts)


def store_memory(customer_id: str, ticket_content: str, agent_response: str):
    """Store facts from this interaction for future recall.

    Two separate add() calls:
    1. The conversation — Mem0 extracts facts about the customer
    2. An explicit action summary — so the action taken is also remembered

    Mem0 focuses on learning about the user, so it may skip assistant
    actions from conversations. The second call ensures actions are stored.
    """
    m = _get_memory()

    # Store the conversation (Mem0 extracts customer facts)
    m.add(
        messages=[
            {"role": "user", "content": ticket_content},
            {"role": "assistant", "content": agent_response},
        ],
        user_id=customer_id,
    )

    # Store the action explicitly (Mem0 would otherwise skip this)
    m.add(
        messages=[
            {"role": "user", "content": f"What happened in the support interaction with {customer_id}?"},
            {"role": "assistant", "content": f"The agent handled the following ticket:\n{ticket_content}\n\nAction taken:\n{agent_response}"},
        ],
        user_id=customer_id,
    )


def clear_memories(customer_id: str):
    """Clear all memories for a customer. Used in experiments."""
    m = _get_memory()
    m.delete_all(user_id=customer_id)


def list_all_memories(customer_id: str) -> list:
    """List all memories for a customer. Used for debugging."""
    m = _get_memory()
    result = m.get_all(user_id=customer_id)
    return result.get("results", []) if result else []
