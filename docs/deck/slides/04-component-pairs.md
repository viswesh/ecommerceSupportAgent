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

<p class="fragment">Markdown policies + RAG.</p>
<p class="fragment">Refund threshold respected.</p>
<p class="fragment">Knowledge base retrieved on demand.</p>

---

## 02 · Tool access

<p class="muted accent">Without it</p>

Agent fabricates order numbers. <br>Cannot verify identity. <br>Refunds are theater.

--

## 02 · Tool access

<p class="muted accent">With it</p>

<p class="fragment">MCP servers. Typed schemas.</p>
<p class="fragment">Real DB reads + writes.</p>
<p class="fragment">Permission scopes in the server.</p>

---

## 03 · Orchestration

<p class="muted accent">Without it</p>

Multi-issue ticket = single response. <br>Refund issued, subscription forgotten. <br>No turn budget = runaway loops.

--

## 03 · Orchestration

<p class="muted accent">With it</p>

<p class="fragment">Claude Agent SDK think-act-observe.</p>
<p class="fragment">Explicit max_turns.</p>
<p class="fragment">Tool-result reflection.</p>

---

## 04 · Guardrails

<p class="muted accent">Without it</p>

Social engineering wins 30-60%. <br>PII leaks when asked nicely. <br>Probabilistic safety = no safety.

--

## 04 · Guardrails

<p class="muted accent">With it</p>

<p class="fragment">NeMo Guardrails Colang rules.</p>
<p class="fragment">Deterministic regex on output.</p>
<p class="fragment">LLM-judged categories on top.</p>

---

## 05 · Memory

<p class="muted accent">Without it</p>

Customer re-explains every time. <br>Knowledge base loads in full. <br>Context window pressure + waste.

--

## 05 · Memory

<p class="muted accent">With it</p>

<p class="fragment">Mem0 + pgvector.</p>
<p class="fragment">RAG retrieves relevant only.</p>
<p class="fragment">4k tokens → 800 tokens.</p>

---

## 06 · Cost controls

<p class="muted accent">Without it</p>

Holiday spike drains budget. <br>Every call to Opus. <br>No per-team caps.

--

## 06 · Cost controls

<p class="muted accent">With it</p>

<p class="fragment">LiteLLM proxy. Tiered routing.</p>
<p class="fragment">Per-team virtual keys.</p>
<p class="fragment">Budget enforced at proxy.</p>

---

## 07 · Observability

<p class="muted accent">Without it</p>

47 refunds at 3am. <br>Found out next day. <br>No way to debug.

--

## 07 · Observability

<p class="muted accent">With it</p>

<p class="fragment">Langfuse session traces.</p>
<p class="fragment">LLM-as-judge evals.</p>
<p class="fragment">Datasets for systematic eval.</p>

---

## 08 · Sandbox

<p class="muted accent">Without it</p>

Tool exec hits production. <br>Bad SQL mutates real state. <br>Prompt injection becomes RCE.

--

## 08 · Sandbox

<p class="muted accent">With it</p>

<p class="fragment">E2B per-ticket sandbox.</p>
<p class="fragment">Disposable filesystem.</p>
<p class="fragment">Multi-tenant by construction.</p>
