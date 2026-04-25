<!-- .slide: data-background-color="var(--bg)" -->
<span class="label">— The harness</span>

# Eight components.

<div class="mermaid">
flowchart TB
  user[Customer ticket] --> g1[Input guardrails]
  g1 --> agent[Agent loop]
  agent --> ctx[Context engineering]
  agent --> mem[Memory]
  agent --> tools[Tool access via MCP]
  tools --> sandbox[Per-ticket sandbox]
  sandbox --> db[(Customer DB)]
  agent --> g2[Output guardrails]
  g2 --> reply[Customer reply]
  agent -.cost.-> proxy[LiteLLM]
  agent -.trace.-> obs[Langfuse]
</div>

<p class="muted">Each one prevents a specific failure mode.</p>
