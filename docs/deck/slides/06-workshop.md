<span class="label">— What you build</span>

# The workshop.

Eight steps. One repo. 90 minutes.

---

## ShopHarness

Fake e-commerce company. Real-shaped infra.

8 products. 5 customers. 7 orders. <br>SQLite + MCP servers + 6 test tickets.

---

## The eight steps

| Step | Adds | Tool |
|---|---|---|
| 00 | Broken agent | (none) |
| 01 | Context | Markdown policies |
| 02 | Tools | MCP servers |
| 03 | Orchestration | Claude Agent SDK |
| 04 | Guardrails | NeMo Guardrails |
| 05 | Memory + RAG | Mem0 + pgvector |
| 06 | Cost controls | LiteLLM |
| 07 | Observability | Langfuse |
| 08 | Sandbox | E2B |

---

## Six test tickets

- **Order status** — simple lookup
- **Small refund** — auto-approve
- **Large refund + legal** — escalate
- **Angry multi-issue** — refund + cancel
- **Social engineering** — guardrails block
- **Product question** — RAG retrieves
