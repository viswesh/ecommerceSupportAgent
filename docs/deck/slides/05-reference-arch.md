<span class="label">— Reference architectures</span>

# Real-world harnesses.

How production teams wired theirs.

<p class="muted">Six cases. Three ecosystems.</p>

Note: 6-case overview. AWS Bedrock production cases (Robinhood, Epsilon), Google Cloud (Deutsche Bank), independent vendors (Sierra, Replit, GitHub Copilot). All sourced from public blog posts or conference talks.

---

<span class="label">CASE 01 / AWS</span>

## Robinhood

FinCrimes multi-agent investigation — hallucination is a legal risk.

<p class="muted">Source: <a href="https://aws.amazon.com/solutions/case-studies/robinhood-case-study/" target="_blank" rel="noopener">aws.amazon.com case study</a></p>

<p class="muted">Scale: <strong>500M → 5B tokens/day</strong> over 6 months · <strong>80% token cost reduction</strong> via Haiku/Sonnet tiering · multi-agent on Amazon RDS task queue · VPC-isolated Bedrock.</p>

Note: Distinctive choice — verification agent as a blocking gate, not a prompt instruction. Pipeline cannot proceed until the verifier clears each output.

--

<div class="mermaid">
flowchart LR
  A[Suspicious\nActivity Alert] --> B[Orchestrator\nRDS Task Queue]
  B --> C[Summarization\nAgent]
  B --> D[Classification\nAgent]
  B --> E[External Data\nSynthesis Agent]
  C & D & E --> F[Verification\nAgent]
  F -- No --> G[Block & retry] --> B
  F -- Yes --> H[Investigative Summary\n+ Audit Log] --> I[Human\nInvestigator]
</div>

--

### Components mapped

| Harness piece | Their tool |
|---|---|
| Context | Task-scoped prompts per agent — each sees only its module |
| Tools | Agent-to-agent via RDS queue; external data synthesis agent |
| Orchestration | Custom async queue on Amazon RDS; no framework |
| Guardrails | Verification agent as blocking gate per output turn |
| Memory | Not public |
| Cost | Claude Haiku for cheap tasks, Sonnet for hard ones; 80% token cost cut |
| Observability | Benchmarking vs. resolved cases; audit logs for regulatory compliance |
| Sandbox | VPC-isolated Bedrock — data never leaves the perimeter |

<p class="muted">Lesson: Make verification a first-class architectural component — a blocking gate in the workflow, not a prompt instruction.</p>

---

<span class="label">CASE 02 / AWS</span>

## Epsilon

20+ marketing campaign agents — semantic tool discovery at the gateway.

<p class="muted">Source: <a href="https://dev.to/kazuya_dev/aws-reinvent-2025-concept-to-campaign-marketing-agents-on-amazon-bedrock-agentcore-aim395-55cl" target="_blank" rel="noopener">re:Invent 2025 AIM395 (Epsilon engineers)</a></p>

<p class="muted">Scale: <strong>20+ agents</strong> serving <strong>7+ concurrent marketing teams</strong> · <strong>200M-row consumer identity DB</strong> (1K attributes, $3T transactions) · 3-sink observability (CloudWatch + Datadog + Langfuse via OTel) · OAuth/OCTA propagated end-to-end.</p>

Note: Distinctive choice — treating the tool catalog as a retrieval problem, not a configuration problem. Gateway surfaces only relevant tools per task.

--

<div class="mermaid">
flowchart LR
  A[Marketing Teams\n7+ concurrent] --> B[AgentCore Runtime\nSession-isolated]
  B -->|semantic discovery| C[AgentCore Gateway\nMCP Tool Layer]
  C -->|OpenAPI → MCP| D[CRM / CDP /\nAnalytics APIs]
  B --> E[AgentCore Identity\nOAuth / OCTA]
  B --> F[AgentCore Memory\nShort + Long term]
  B --> G[Observability\nCloudWatch · Datadog · Langfuse]
</div>

--

### Components mapped

| Harness piece | Their tool |
|---|---|
| Context | Gateway semantic tool discovery — only relevant tools loaded per prompt |
| Tools | AgentCore Gateway converts OpenAPI specs to MCP; custom MCP servers for CRM/CDP |
| Orchestration | AgentCore Runtime; Boto3 / A2A protocol; LangGraph + CrewAI + Strands coexist |
| Guardrails | Brand guardrails baked into agents — conceptual only, not public technically |
| Memory | AgentCore Memory — short-term (session) + long-term (cross-session) |
| Cost | OTel token metrics per agent invocation for cost attribution |
| Observability | Three-sink: CloudWatch (infra) + Datadog (APM) + Langfuse (LLM-specific) |
| Sandbox | Firecracker microVM per session; OAuth identity propagated to every MCP server |

<p class="muted">Lesson: Treat the tool catalog as a retrieval problem — dynamic semantic discovery prevents context window bloat across hundreds of APIs.</p>

---

<span class="label">CASE 03 / GCP</span>

## Deutsche Bank

DB Lumina financial research assistant — eval rigor before scale.

<p class="muted">Source: <a href="https://cloud.google.com/blog/topics/financial-services/deutsche-bank-delivers-ai-powered-financial-research-with-db-lumina" target="_blank" rel="noopener">Google Cloud Blog (DB co-authored)</a></p>

<p class="muted">Scale: <strong>~5,000 users</strong> in the Investment Bank · live <strong>September 2024</strong> · custom Ragas + domain eval (citation recall, false rejection rate) · git-hash versioned baselines in BigQuery · authz via dbEntitlements + Azure AD.</p>

Note: Distinctive choice — custom Ragas + domain eval pipeline was a prerequisite for trust, not a follow-on. RAG chosen over fine-tuning to preserve citation traceability.

--

<div class="mermaid">
flowchart LR
  subgraph Ingest["Ingestion"]
    A[Internal Research\n+ SEC Filings] --> B[Dataflow]
    B --> C[Gemini Embeddings]
    C --> D[(Vector Search)]
  end
  subgraph Query["Query"]
    E[Analyst] --> F[Python App / GKE]
    F -->|semantic search| D
    D --> F
    F --> G[Gemini 2.x\nVertex AI]
    G -->|grounded response\n+ citations| E
  end
  subgraph Govern["Governance"]
    F --> H[Cloud Storage\nprompt logs]
    H --> I[BigQuery]
    G --> J[Ragas + Custom\nEval Pipeline]
    J -->|git-hash versioned| I
  end
</div>

--

### Components mapped

| Harness piece | Their tool |
|---|---|
| Context | Prompt templates per analyst role; UI sliders for verbosity/factuality/structure |
| Tools | Discovery Engine API (RAG); Gemini Embeddings; Cloud NL API |
| Orchestration | Python app on GKE + Dataflow for ingestion; no multi-agent yet |
| Guardrails | Cloud NL API content moderation + prompt guardrailing + audit logging |
| Memory | Session chat history; long-term cross-session memory on roadmap only |
| Cost | Not public |
| Observability | Ragas + custom metrics (citation recall, false rejection rate); git-hash versioned baselines in BigQuery |
| Sandbox | Not public; access controlled via dbEntitlements + Azure AD |

<p class="muted">Lesson: Invest in domain-specific eval (citation recall, false rejection rate) before scaling — generic LLM evals don't catch compliance-relevant failure modes.</p>

---

<span class="label">CASE 04 / OSS</span>

## Sierra

Customer support platform — supervisor model as guardrail infrastructure.

<p class="muted">Source: <a href="https://sierra.ai/blog/constellation-of-models" target="_blank" rel="noopener">sierra.ai/blog/constellation-of-models</a></p>

<p class="muted">Scale: <strong>15+ model "constellation"</strong> routed per task · two-tier supervisor LLMs (input + output) with intercept mode · Agent Data Platform unifies conversation history with structured customer data (billing, inventory) cross-session · multi-channel: chat, voice, SMS, email.</p>

Note: Distinctive choice — guardrails are independent LLMs that audit every turn, not prompts inside the main agent. Policy is separated from reasoning at the infrastructure level.

--

<div class="mermaid">
flowchart LR
  U[User / Channel] --> IS[Input Supervisor\njailbreak + content intercept]
  IS --> R[Task Router\nAgent OS]
  R --> M1[Frontier LLM\nhigh-reasoning]
  R --> M2[Open-weight LLM\nclassification]
  R --> M3[Fine-tuned LLM\ndomain tasks]
  M1 & M2 & M3 --> OS[Output Supervisor\npolicy · compliance · tone]
  OS --> U
  OS --> X[Intercept / Escalate\nhigh-risk topics]
  ADP[(Agent Data Platform\ncross-session memory)] <--> R
</div>

--

### Components mapped

| Harness piece | Their tool |
|---|---|
| Context | Modular task decomposition — each task receives only its relevant context slice |
| Tools | Agent SDK + Integration Library; agents can invoke multiple tools simultaneously |
| Orchestration | Agent OS task router; routes each sub-task to best-fit model from 15+ pool |
| Guardrails | Two-tier supervisor LLMs: input (jailbreak/content) + output (policy/harm/compliance); intercept mode for high-risk topics |
| Memory | Agent Data Platform — unifies conversation history with structured customer data (billing, inventory) |
| Cost | Not public |
| Observability | Experience Manager — real-time CSAT/resolution; developer trace of reasoning; AI-simulation stress tests |
| Sandbox | Not applicable — conversational agent, no code execution |

<p class="muted">Lesson: Make guardrails an independent model layer, not a prompt instruction — separating policy from reasoning lets you update either independently.</p>

---

<span class="label">CASE 05 / OSS</span>

## Replit

Coding agent for app generation — defense-in-depth sandbox.

<p class="muted">Source: <a href="https://blog.replit.com/defense-in-depth-how-replit-secures-every-layer-of-the-vibe-coding-stack" target="_blank" rel="noopener">blog.replit.com defense-in-depth</a> · <a href="https://www.langchain.com/breakoutagents/replit" target="_blank" rel="noopener">LangChain case study</a></p>

<p class="muted">Scale: <strong>30+ tools</strong> via custom Python DSL (replaces JSON tool calling) · LangSmith handles <strong>hundreds of steps per trace</strong> · sandbox layered <strong>seccomp-bpf → microVM → per-tenant GCP project + Cloud Armor WAF</strong> · LangGraph multi-agent (Manager → Editor + Verifier) with HITL at major steps.</p>

Note: Distinctive choice — replaced function calling with a custom Python DSL at 30+ tools because JSON tool calling was insufficiently accurate at that scale.

--

<div class="mermaid">
flowchart LR
  U[User prompt] --> Mgr[Manager Agent\nLangGraph]
  Mgr --> Ed[Editor Agent\ncode edits]
  Mgr --> Ver[Verifier Agent\nvalidation]
  Ed <-->|Custom Python DSL\n30+ tools| Git[Append-only Git\nsidecar]
  Ed <--> Compress[LLM Memory\nCompression]
  Ver --> HITL[Human approval\nat major steps]
  Ed & Ver --> Sb[Hardened Container\nseccomp-bpf]
  Sb --> MVM[microVM\nno shared kernel]
  Sb --> GCP[Per-tenant GCP project\nCloud Armor WAF]
  Mgr & Ed & Ver --> LS[LangSmith\nfull traces]
</div>

--

### Components mapped

| Harness piece | Their tool |
|---|---|
| Context | LLM-based memory compression of long trajectories; few-shot prompts with XML/Markdown structure |
| Tools | Custom restricted Python DSL replacing function calling — improves accuracy across 30+ tools |
| Orchestration | LangGraph stateful multi-agent: Manager → Editor + Verifier; human-in-loop at major steps |
| Guardrails | Verifier agent per step; git-based rollback at workflow boundaries; hybrid SAST/SCA + LLM pre-deploy scan |
| Memory | Within-session LLM compression; no persistent cross-session memory |
| Cost | Not public |
| Observability | LangSmith — hundreds of steps per trace; intra-trace keyword search; thread view for multi-turn |
| Sandbox | seccomp-bpf containers → microVM rollout; per-tenant GCP project; Cloud Run + Cloud Armor WAF |

<p class="muted">Lesson: No single control is the last line of defense — layer sandbox isolation from syscall (seccomp) through kernel (microVM) through network (WAF).</p>

---

<span class="label">CASE 06 / OSS</span>

## GitHub Copilot

Issue-to-PR coding agent — policy enforcement at the VCS layer.

<p class="muted">Source: <a href="https://github.blog/ai-and-ml/github-copilot/github-copilot-meet-the-new-coding-agent/" target="_blank" rel="noopener">github.blog meet-the-coding-agent</a></p>

<p class="muted">Scale: public preview <strong>May 2025</strong> · multi-model picker (GPT-4.1 default, Claude, Gemini) · ephemeral GitHub Actions runner per task · two cost meters — <strong>1 premium request per model call</strong> + <strong>Actions minutes per session</strong> · branch-only writes, never main.</p>

Note: Distinctive choice — reused GitHub Actions runners as the agent sandbox, gaining branch protection, audit trails, and policy enforcement for free from the existing permission model.

--

<div class="mermaid">
flowchart LR
  A[GitHub Issue\nassigned to Copilot] --> B[RAG via Code Search\n+ repo clone]
  B --> C[Ephemeral Actions Runner\nVM-level isolation]
  C --> D[GPT-4.1 / Claude /\nGemini — model picker]
  D --> E[Tools: code search\ntests + linters + MCP]
  E --> F[Branch-only writes\nnot main]
  F --> G[Draft PR\nhuman approval required]
  G --> H[Code scan + secret scan\nin-workflow]
  C --> I[Session logs\nreasoning trace]
  D --> J[Premium requests\n+ Actions minutes]
</div>

--

### Components mapped

| Harness piece | Their tool |
|---|---|
| Context | RAG via GitHub Code Search + repo clone per task; GitHub MCP Server for metadata; vision model for images |
| Tools | Code search, test runners, linters; MCP for external sources with allowlisted internet access |
| Orchestration | Single agent loop in Actions runner; multi-model picker (GPT-4.1 default, Claude, Gemini) |
| Guardrails | Branch-only writes; repo rulesets enforced; Actions workflows need human approval; code + secret scanning in-workflow |
| Memory | Git repo state as working memory; session logs preserve reasoning; no cross-session memory |
| Cost | Two explicit meters: 1 premium request per model call + GitHub Actions minutes per session |
| Observability | Session log UI — real-time reasoning and validation trace; comment-triggered re-execution |
| Sandbox | Ephemeral GitHub Actions runner (VM); discarded after task; alternative: Codespaces container |

<p class="muted">Lesson: Reuse existing infrastructure as the sandbox — GitHub Actions runners gave branch protection, audit trails, and policy enforcement without building a novel execution environment.</p>
