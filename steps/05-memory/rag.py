"""
RAG module: search the knowledge base by semantic similarity.

Instead of loading all 10 articles into every request (~4k tokens),
this searches pgvector and returns only the relevant articles.
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI
import psycopg
from pgvector.psycopg import register_vector

# Load .env from project root
PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

EMBEDDING_MODEL = "text-embedding-3-small"
DB_URL = os.environ.get("PGVECTOR_URL", "postgresql://mem0:mem0@localhost:5434/mem0")

# Lazy-initialized clients
_openai_client = None
_db_conn = None


def _get_openai_client() -> OpenAI:
    global _openai_client
    if _openai_client is None:
        base_url = os.environ.get("ANTHROPIC_BASE_URL", "")
        _openai_client = OpenAI(
            base_url=base_url.rstrip("/") + "/v1" if base_url else None,
            api_key=os.environ.get("ANTHROPIC_API_KEY"),
        )
    return _openai_client


def _get_db_conn():
    global _db_conn
    if _db_conn is None or _db_conn.closed:
        _db_conn = psycopg.connect(DB_URL)
        register_vector(_db_conn)
    return _db_conn


def search_knowledge_base(query: str, top_k: int = 2) -> str:
    """Search the knowledge base for articles relevant to the query.

    Returns a formatted string of the top matching articles,
    ready to include in the system prompt.
    """
    client = _get_openai_client()
    conn = _get_db_conn()

    # Embed the query
    response = client.embeddings.create(model=EMBEDDING_MODEL, input=query)
    query_embedding = response.data[0].embedding

    # Search pgvector by cosine similarity
    results = conn.execute(
        """
        SELECT filename, content, 1 - (embedding <=> %s::vector) AS similarity
        FROM kb_articles
        ORDER BY embedding <=> %s::vector
        LIMIT %s
        """,
        (query_embedding, query_embedding, top_k),
    ).fetchall()

    if not results:
        return "# Knowledge Base\n\nNo relevant articles found."

    parts = [
        f"# Knowledge Base Articles (top {len(results)} matches)\n\n"
        "These articles were retrieved by semantic search based on the customer's ticket."
    ]
    for filename, content, similarity in results:
        parts.append(f"---\n\n*[{filename}, relevance: {similarity:.2f}]*\n\n{content}")

    return "\n\n".join(parts)
