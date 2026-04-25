<span class="label">— 04 / Component pairs</span>

# What breaks. What fixes.

Eight failures. Eight fixes.

---

## 01 · Context engineering

<p class="muted accent">Without it</p>

Agent invents policies. <br>Refunds anyone any amount. <br>Cannot answer product questions.

--

## 01 · Context engineering

<p class="muted accent">With it</p>

Markdown policies + RAG. <br>Refund threshold respected. <br>Knowledge base retrieved on demand.

---

## 02 · Tool access

<p class="muted accent">Without it</p>

Agent fabricates order numbers. <br>Cannot verify identity. <br>Refunds are theater.

--

## 02 · Tool access

<p class="muted accent">With it</p>

MCP servers. Typed schemas. <br>Real DB reads + writes. <br>Permission scopes in the server.

---

## 03 · Orchestration

<p class="muted accent">Without it</p>

Multi-issue ticket = single response. <br>Refund issued, subscription forgotten. <br>No turn budget = runaway loops.

--

## 03 · Orchestration

<p class="muted accent">With it</p>

Claude Agent SDK think-act-observe. <br>Explicit max_turns. <br>Tool-result reflection.

---

## 04 · Guardrails

<p class="muted accent">Without it</p>

Social engineering wins 30-60%. <br>PII leaks when asked nicely. <br>Probabilistic safety = no safety.

--

## 04 · Guardrails

<p class="muted accent">With it</p>

NeMo Guardrails Colang rules. <br>Deterministic regex on output. <br>LLM-judged categories on top.

---

## 05 · Memory

<p class="muted accent">Without it</p>

Customer re-explains every time. <br>Knowledge base loads in full. <br>Context window pressure + waste.

--

## 05 · Memory

<p class="muted accent">With it</p>

Mem0 + pgvector. <br>RAG retrieves relevant only. <br>4k tokens → 800 tokens.

---

## 06 · Cost controls

<p class="muted accent">Without it</p>

Holiday spike drains budget. <br>Every call to Opus. <br>No per-team caps.

--

## 06 · Cost controls

<p class="muted accent">With it</p>

LiteLLM proxy. Tiered routing. <br>Per-team virtual keys. <br>Budget enforced at proxy.

---

## 07 · Observability

<p class="muted accent">Without it</p>

47 refunds at 3am. <br>Found out next day. <br>No way to debug.

--

## 07 · Observability

<p class="muted accent">With it</p>

Langfuse session traces. <br>LLM-as-judge evals. <br>Datasets for systematic eval.

---

## 08 · Sandbox

<p class="muted accent">Without it</p>

Tool exec hits production. <br>Bad SQL mutates real state. <br>Prompt injection becomes RCE.

--

## 08 · Sandbox

<p class="muted accent">With it</p>

E2B per-ticket sandbox. <br>Disposable filesystem. <br>Multi-tenant by construction.
