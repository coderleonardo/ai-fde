# FDE Course — Summaries & Examples

Study notes for the course **"AI FDE: The Forward Deployed Engineer & Agentic AI Architect"**
by Ed Donner. Each day has a note with the deck's main ideas, diagrams and 1–3 worked
examples grounded in this repo's UnderCover build. Each week also has a one-page summary
sheet.

## Start here: the summary sheets

Read the week's summary sheet first. It fits the whole week on one page, and every section
links to the day note that goes deeper.

| Week | Summary sheet | What it covers |
|---|---|---|
| 1 — Become an AI Engineer | [Week 1 summary sheet](week-1/week-1-summary-sheet.md) | How LLMs become products, agents and harnesses, model selection and token cost, coding agents and the ADLC, open-weight and local models |
| 2 — Become an AI Architect | [Week 2 summary sheet](week-2/week-2-summary-sheet.md) | Agent architecture and its traps, evals and observability, agentic RAG, MCP and memory, durable state and human-in-the-loop, swarms, self-improvement |
| 3 — Become an AI FDE | [Week 3 summary sheet](week-3/week-3-summary-sheet.md) | Delivering an AI project, autonomy and responsible AI, security and gateways, the context layer, production deployment, AWS AgentCore |

**How to use them**

1. **Recall or orient:** skim the sheet to find the topic you need.
2. **Go deeper:** follow the sheet's link to the day note for the concepts, diagrams and
   examples.
3. **Go to the source:** the day note's References section points to the deck's extracted
   text and the labs.

## Day notes

Each day note has the same sections: learning objectives, key concepts (with diagrams),
best-practice examples, the UnderCover connection, pitfalls, and references. Some notes
also have a section on what that day's labs showed.

### Week 1 — Become an AI Engineer

| Day | Note | Topic |
|---|---|---|
| W1D1 | [Path to FDE](week-1/W1D1-path-to-fde.md) | The FDE role, the three disciplines, setup |
| W1D2 | [Frontier LLMs & Agents](week-1/W1D2-frontier-llms-and-agents.md) | How LLMs become products, model selection, agents |
| W1D3 | [Coding Agents & the ADLC](week-1/W1D3-coding-agents-and-adlc.md) | Claude Code, AGENTS.md, controls, the ADLC |
| W1D4 | [Open-Source, Local & Token Cost](week-1/W1D4-open-source-local-token-cost.md) | Open-weight models, MoE, quantization, cost |
| W1D5 | [Harness Engineering](week-1/W1D5-harness-engineering.md) | Claude Agent SDK, Deep Agents, building a harness |

### Week 2 — Become an AI Architect

| Day | Note | Topic |
|---|---|---|
| W2D1 | [Architecture, Evals & Observability](week-2/W2D1-architecture-evals-observability.md) | Agent architecture, metrics with formulas, Langfuse experiments |
| W2D2 | [Agentic RAG, MCP & Memory](week-2/W2D2-agentic-rag-mcp-memory.md) | Retrieval, MCP host/client/server, memory kinds |
| W2D3 | [Durable State & Human in the Loop](week-2/W2D3-durable-state-and-hitl.md) | LangGraph state and checkpoints, Supabase, HITL |
| W2D4 | [Agent Swarms](week-2/W2D4-agent-swarms.md) | Teams, swarms and fleets, a dispatcher with parallel claim agents |
| W2D5 | [Self-Improvement & RSI](week-2/W2D5-self-improvement-rsi.md) | The improver loop, an LLM judge, held-out data |

### Week 3 — Become an AI FDE

| Day | Note | Topic |
|---|---|---|
| W3D1 | [AI Solutions Architect](week-3/W3D1-ai-solutions-architect.md) | The delivery lifecycle, autonomy, the committee's three questions, AWS setup |
| W3D2 | [Security, Guardrails & API Gateways](week-3/W3D2-security-guardrails-api-gateways.md) | The lethal trifecta, guardrails, Lambda, AgentCore Gateway and Policy |
| W3D3 | [Context Layer & Integrations](week-3/W3D3-context-layer-and-integrations.md) | Enterprise context layer, memory, Gateway |
| W3D4 | [Production Deployment](week-3/W3D4-production-deployment.md) | AgentCore Runtime, sending decisions back |
| W3D5 | [Capstone](week-3/W3D5-capstone.md) | The UnderCover Copilot, handover |

## Sources & provenance

- Extracted plain text of the decks and handouts: [`../_extracted`](../_extracted). The
  original slide files aren't in the repo; they come with the course.
- The examples adapt real repo files such as [`src/undercover/agent/`](../../../src/undercover/agent),
  [`data/`](../../../data), [`context/`](../../../context) and the labs in
  [`labs/`](../../../labs). They are illustrative snippets and don't change product code.
- The plan that produced these notes: [`PLAN.md`](PLAN.md).
