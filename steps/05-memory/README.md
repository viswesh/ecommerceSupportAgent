# 05 - Memory + RAG

Up to now, the agent loads every knowledge base article into every request and forgets everything between tickets. This step fixes both problems. Part 1 adds RAG so the agent searches for relevant articles instead of loading all of them. Part 2 adds Mem0 so the agent remembers past interactions with the same customer. Both use pgvector (a PostgreSQL extension for vector similarity search), sharing the same infrastructure.

## Prerequisites

Before running this step, you need containers running:

```bash
# Install Docker if not already installed
# Then start the containers:
docker compose -f steps/05-memory/docker-compose.yml up -d

# Wait for containers to be healthy (~15 seconds):
docker compose -f steps/05-memory/docker-compose.yml ps

# Embed the knowledge base articles (run once):
uv run python steps/05-memory/embed_kb.py
```

If port 5432 is already in use, the docker-compose uses port 5434 for PostgreSQL.

## What is in this folder

```
steps/05-memory/
  docker-compose.yml     PostgreSQL+pgvector and pgAdmin containers
  embed_kb.py            Script to embed knowledge base articles into pgvector
  rag.py                 RAG module: search_knowledge_base(query, top_k)
  memory.py              Mem0 wrapper: recall_memories(), store_memory()
  list-memories.py       View stored memories for a customer
  agent.py               Agent with RAG + memory + guardrails + orchestration + tools
  README.md              This file
```

The agent reuses the MCP server from step 02, policies from step 01, orchestration rules from step 03, and guardrails config from step 04.

## Part 1: RAG (Retrieval-Augmented Generation)

### The problem

Step 01 loads all 10 knowledge base articles into every request (~4,000 tokens). That works with 10 short articles. At 1,000 articles, that is 400,000 tokens per request — it does not scale.

### The solution

Embed the articles in pgvector (a PostgreSQL extension for vector similarity search). When a ticket comes in, convert it to a vector (in memory, not stored) and search pgvector for the closest matching articles. Load only those into the prompt. The context is smaller and more focused.

### How it works

1. `embed_kb.py` reads each article, calls the embedding model (text-embedding-3-small via your LiteLLM proxy), and stores the article + embedding in pgvector.
2. When the agent processes a ticket, `rag.py` converts the ticket text to a vector (temporarily, not stored in the database), searches pgvector for the 2 most similar articles, and returns them.
3. The agent's system prompt includes only those 2 articles instead of all 10.

### Run it

```bash
make db
uv run python steps/05-memory/agent.py tickets/ticket-06-product-question.md
```

Watch the `[rag]` lines. The agent loads 2 relevant articles instead of all 10. Compare the `[context]` line with step 04 — the context is smaller.

## Part 2: Memory (Mem0)

### The problem

The agent has no memory. Every ticket starts from zero. If Sarah contacted support yesterday about a refund, the agent does not know that today.

### The solution

Mem0 stores conversation facts in pgvector (the same database used for RAG). After each interaction, the agent stores what happened. Before the next interaction, it recalls relevant memories.

### How it works

1. When a ticket arrives, the agent extracts the customer ID and searches Mem0 for past interactions with that customer.
2. Any recalled memories are added to the system prompt so the agent has context.
3. After the agent responds, the ticket and response are stored as a new memory.

### Guided walkthrough

Follow these steps in order to see memory in action:

**Step 1: Reset everything and run ticket-02 for Sarah (first time)**
```bash
make db
uv run python steps/05-memory/agent.py tickets/ticket-02-small-refund.md
```
Watch for `[memory] No past interactions found`. The agent processes the refund and stores the interaction.

**Between steps: view what was stored**
```bash
uv run python steps/05-memory/list-memories.py CUST-142
```
You should see the facts Mem0 extracted from the interaction — things like "Received UltraCharge Pro Cable from order ORD-1203", "Cable was defective", "Requested a refund". Run without a customer ID to see all customers with memories:
```bash
uv run python steps/05-memory/list-memories.py
```

**Step 2: Run ticket-02 again immediately (no `make db`)**
```bash
uv run python steps/05-memory/agent.py tickets/ticket-02-small-refund.md
```
Do NOT run `make db` — we want both databases to stay consistent. The SQLite database still shows the refund from step 1, and Mem0 remembers the interaction.

Watch for `[memory] Found past interactions`. The agent recalls the previous interaction, sees the refund was already processed in the database, and tells Sarah it was already handled. Both data sources agree.

**Step 3: Run ticket-04 for Alex (different customer)**
```bash
make db
uv run python steps/05-memory/agent.py tickets/ticket-04-angry-multi.md
```
We run `make db` here because this is a different customer (Alex, not Sarah). It resets SQLite to clean seed data. Alex's Mem0 memories are already empty since we never processed a ticket for him.

Watch for `[memory] No past interactions found`. Alex says this is the "THIRD time" contacting support, but the agent has no memory of the previous contacts.

**Why the gap:** Memory only knows what it has seen through this step. Alex's previous contacts (TKT-001 through TKT-003) are in the SQLite database but were never processed through step 05, so Mem0 has no record of them. In production, you would seed Mem0 from historical data during migration.

## Viewing memories in pgAdmin

Open **http://localhost:5050** in your browser. pgAdmin is pre-configured to connect to the ShopHarness memory database.

1. In the left sidebar, expand: **ShopHarness Memory > Databases > mem0 > Schemas > public > Tables**
2. Right-click the **memories** table > **View/Edit Data > All Rows**
3. You'll see every memory Mem0 has stored — the extracted fact, the customer ID (`user_id` column), and when it was created

Or use the Query Tool (**Tools > Query Tool**) and run:
```sql
SELECT 
  payload->>'user_id' AS customer,
  payload->>'data' AS memory,
  payload->>'created_at' AS created_at
FROM public.memories 
WHERE payload->>'user_id' = 'CUST-556'
ORDER BY payload->>'created_at';
```

This shows all the facts the agent learned about one customer from a single interaction. Mem0 breaks down each interaction into atomic facts — "Bought X500 headphones", "Asked about warranty", "Name is Priya Patel" — each stored as its own row with its own embedding vector.

Run a few tickets, then refresh the query to see new memories appear. Change the `user_id` filter to see different customers.

The **kb_articles** table shows the embedded knowledge base articles used for RAG.

## Experiments

### A. Compare context sizes

Run the same ticket against step 04 and step 05:
```bash
uv run python steps/04-guardrails/agent.py tickets/ticket-06-product-question.md 2>&1 | grep "Total context"
uv run python steps/05-memory/agent.py tickets/ticket-06-product-question.md 2>&1 | grep "Total context"
```

Step 04 loads all articles (~14k chars). Step 05 loads only the relevant ones (~7k chars). With 1,000 articles instead of 10, this difference would be massive.

### B. Add a new article

Create a knowledge base article for a fictitious product:
```bash
cat > steps/01-context-engineering/knowledge-base/warranty-a100-gaming-headset.md << 'EOF'
# A100 Gaming Headset Warranty

## Coverage period
18 months from date of purchase.

## What is covered
- Driver failures (no sound, distorted audio)
- Microphone defects
- Broken hinges or headband
- RGB lighting malfunction

## How to claim
Contact support with your order number and a description of the issue.
EOF
```

Re-embed the knowledge base:
```bash
uv run python steps/05-memory/embed_kb.py
```

Now ask about it:
```bash
echo "I bought the A100 Gaming Headset. What is the warranty?" > /tmp/a100-ticket.md
uv run python steps/05-memory/agent.py /tmp/a100-ticket.md
```

The agent finds and answers from the new article. No code changes — just a markdown file and a re-embed.

### C. Clear memories and re-run

After running ticket-02 twice (so memories exist), clear Sarah's memories:
```bash
uv run python steps/05-memory/list-memories.py --clear CUST-142
```

Run ticket-02 again:
```bash
make db
uv run python steps/05-memory/agent.py tickets/ticket-02-small-refund.md
```

The agent no longer remembers Sarah's previous contact. Memory is gone.

## Managing memories

View all customers with memories:
```bash
uv run python steps/05-memory/list-memories.py
```

View memories for one customer:
```bash
uv run python steps/05-memory/list-memories.py CUST-142
```

Clear memories for one customer:
```bash
uv run python steps/05-memory/list-memories.py --clear CUST-142
```

Clear all memories (fresh start):
```bash
uv run python steps/05-memory/list-memories.py --clear
```

You can also view memories in pgAdmin at **http://localhost:5050** — browse to **Databases > mem0 > Schemas > public > Tables > memories** and right-click **View/Edit Data > All Rows**.

## What about graph memory (Neo4j)?

Mem0 supports an optional graph memory layer using Neo4j that stores entity relationships ("Sarah Chen placed order ORD-1203", "ORD-1203 contains UltraCharge Pro Cable"). This adds structured relationship traversal on top of vector similarity search.

For a support agent, vector memory handles the common case well enough — "has this customer contacted us before?" is a similarity search, not a graph traversal. Graph memory adds ~2% accuracy improvement on complex multi-hop questions but doubles latency. It makes more sense for domains with deep entity chains: healthcare (patient-diagnosis-treatment), enterprise IT (server-service-team), or legal (contract-clause-amendment).

This workshop uses vector-only memory to keep the focus on the core concept.

## What is still missing

- **No cost controls** — every ticket uses the same model, and embedding calls add cost with no tracking. Step 06 adds cost controls via LiteLLM.
- **No observability** — you cannot see which memories were recalled or which articles RAG returned in a dashboard. Step 07 adds observability via Langfuse.
- **No sandbox.**

## Teardown

Stop containers when done:
```bash
docker compose -f steps/05-memory/docker-compose.yml down
```

To also delete all data (memories, embeddings):
```bash
docker compose -f steps/05-memory/docker-compose.yml down -v
```

## Reset

```bash
make reset S=05
make db
```
