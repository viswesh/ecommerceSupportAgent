"""
Embed knowledge base articles into pgvector.

Run this once after starting containers, and again after adding new articles.

Usage:
    uv run python steps/05-memory/embed_kb.py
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

# Knowledge base articles live in step 01
KB_DIR = Path(__file__).parent.parent / "01-context-engineering" / "knowledge-base"

# Embedding config
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMS = 1536

# Database config
DB_URL = os.environ.get("PGVECTOR_URL", "postgresql://mem0:mem0@localhost:5434/mem0")


def get_embedding(client: OpenAI, text: str) -> list[float]:
    """Get embedding for a text string."""
    response = client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=text,
    )
    return response.data[0].embedding


def setup_table(conn):
    """Create the knowledge base table if it does not exist."""
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS kb_articles (
            id SERIAL PRIMARY KEY,
            filename TEXT UNIQUE NOT NULL,
            content TEXT NOT NULL,
            embedding vector({EMBEDDING_DIMS})
        )
    """)
    conn.commit()


def embed_articles():
    """Read all knowledge base articles, embed them, store in pgvector."""

    # Connect to the LiteLLM proxy for embeddings
    base_url = os.environ.get("ANTHROPIC_BASE_URL", "")
    client = OpenAI(
        base_url=base_url.rstrip("/") + "/v1" if base_url else None,
        api_key=os.environ.get("ANTHROPIC_API_KEY"),
    )

    conn = psycopg.connect(DB_URL)
    register_vector(conn)
    setup_table(conn)

    articles = sorted(KB_DIR.glob("*.md"))
    print(f"Found {len(articles)} knowledge base articles\n")

    embedded = 0
    skipped = 0

    for article_path in articles:
        filename = article_path.name
        content = article_path.read_text()

        # Check if already embedded
        existing = conn.execute(
            "SELECT id FROM kb_articles WHERE filename = %s", (filename,)
        ).fetchone()

        if existing:
            print(f"  [skip] {filename} (already embedded)")
            skipped += 1
            continue

        # Embed and store
        embedding = get_embedding(client, content)
        conn.execute(
            "INSERT INTO kb_articles (filename, content, embedding) VALUES (%s, %s, %s)",
            (filename, content, embedding),
        )
        conn.commit()
        print(f"  [embed] {filename} ({len(content):,} chars)")
        embedded += 1

    conn.close()
    print(f"\nDone: {embedded} embedded, {skipped} skipped (already existed)")
    print(f"Total articles in pgvector: {embedded + skipped}")


if __name__ == "__main__":
    print("=" * 60)
    print("EMBEDDING KNOWLEDGE BASE ARTICLES")
    print("=" * 60)

    if not KB_DIR.exists():
        print(f"Error: knowledge base not found at {KB_DIR}")
        exit(1)

    try:
        embed_articles()
    except Exception as e:
        print(f"\nError: {e}")
        print("\nTroubleshooting:")
        print("  - Are containers running? docker compose -f steps/05-memory/docker-compose.yml ps")
        print("  - Is the LiteLLM proxy configured? Check ANTHROPIC_BASE_URL in .env")
        exit(1)
