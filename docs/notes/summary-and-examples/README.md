# FDE Course — Summaries & Examples

Study notes for the course **"AI FDE: The Forward Deployed Engineer & Agentic AI Architect"**,
built from the slide decks and handouts in
[`../FDE-Slides-and-Handouts`](../FDE-Slides-and-Handouts).

Each note captures the main content of a day's deck and adds **1–3 clear, useful
examples** that apply the concepts using the course's real stack (OpenRouter, LangChain
`create_agent`, Claude Agent SDK, Deep Agents, LangGraph, MCP, AWS AgentCore, Supabase).
Examples are **grounded in the UnderCover repo** — they adapt real files such as
[`agent/main.py`](../../../agent/main.py), [`data/`](../../../data),
[`context/`](../../../context) and the product briefs in [`labs/`](../../../labs).

> How to read these: start with the day's deck, then use the matching note here as a
> recap plus a set of worked examples you can adapt into the UnderCover build.

## How each note is structured

- **Learning objectives** — what you can do by the end of the day.
- **Key concepts** — the main ideas, definitions and quotes from the deck.
- **Best-practice example(s)** — 1–3 worked examples grounded in the repo.
- **UnderCover connection** — how the day maps onto the product build.
- **Pitfalls & best practices** — a short do/don't checklist.
- **References** — the deck and handout the note draws from.

## Week 1 — Become an AI Engineer

| Day | Note | Topic |
|---|---|---|
| W1D1 | [Path to FDE](week-1/W1D1-path-to-fde.md) | The FDE role, the three disciplines, setup |
| W1D2 | [Frontier LLMs & Agents](week-1/W1D2-frontier-llms-and-agents.md) | How LLMs become products, model selection, agents |
| W1D3 | [Coding Agents & the ADLC](week-1/W1D3-coding-agents-and-adlc.md) | Claude Code, AGENTS.md, controls, the ADLC |
| W1D4 | [Open-Source, Local & Token Cost](week-1/W1D4-open-source-local-token-cost.md) | Open-weight models, MoE, quantization, cost |
| W1D5 | [Harness Engineering](week-1/W1D5-harness-engineering.md) | Claude Agent SDK, Deep Agents, building a harness |
| — | [Week 1 summary sheet](week-1/week-1-summary-sheet.md) | One-page recap from the handout |

## Week 2 — Become an AI Architect

| Day | Note | Topic |
|---|---|---|
| W2D1 | [Architecture, Evals & Observability](week-2/W2D1-architecture-evals-observability.md) | Agent architecture, evals, Langfuse |
| W2D2 | [Agentic RAG, MCP & Memory](week-2/W2D2-agentic-rag-mcp-memory.md) | Retrieval, MCP, memory |
| W2D3 | [Durable State & Human in the Loop](week-2/W2D3-durable-state-and-hitl.md) | LangGraph checkpoints, Supabase, HITL |
| W2D4 | [Agent Swarms](week-2/W2D4-agent-swarms.md) | Dispatcher + parallel claim agents, evaluations |
| W2D5 | [Self-Improvement & RSI](week-2/W2D5-self-improvement-rsi.md) | Versioned config, an improver agent, sign-in |
| — | [Week 2 summary sheet](week-2/week-2-summary-sheet.md) | One-page recap from the handout |

## Week 3 — Become an AI FDE

| Day | Note | Topic |
|---|---|---|
| W3D1 | [AI Solutions Architect](week-3/W3D1-ai-solutions-architect.md) | Discovery to delivery, cloud, AWS/Render |
| W3D2 | [Security, Guardrails & API Gateways](week-3/W3D2-security-guardrails-api-gateways.md) | API keys, prompt-injection checks, Lambda |
| W3D3 | [Context Layer & Integrations](week-3/W3D3-context-layer-and-integrations.md) | Enterprise context layer, memory, Gateway |
| W3D4 | [Production Deployment](week-3/W3D4-production-deployment.md) | AgentCore Runtime, sending decisions back |
| W3D5 | [Capstone](week-3/W3D5-capstone.md) | The UnderCover Copilot, handover |
| — | [Week 3 summary sheet](week-3/week-3-summary-sheet.md) | One-page recap from the handout |

## Sources & provenance

- Slides and handouts: [`../FDE-Slides-and-Handouts`](../FDE-Slides-and-Handouts).
- Extracted plain text (working reference): [`../_extracted`](../_extracted).
- The plan that produced these notes: [`PLAN.md`](PLAN.md).

Examples adapt real repo files and are illustrative snippets inside the notes; they do
not change any product code.
