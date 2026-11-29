# Plan: Summaries & Examples from the FDE Course Slides

## Goal

For each slide deck in `docs/notes/FDE-Slides-and-Handouts`, produce a markdown
study note in `docs/notes/summary-and-examples` that:

1. Captures the **main content** of the deck (concepts, definitions, decisions, diagrams-as-text).
2. Adds **worked examples** that follow best practices for the subject, using the
   same stack the course uses (OpenRouter, LangChain `create_agent`, Claude Agent SDK,
   Deep Agents, LangGraph, MCP, AWS AgentCore, Supabase).
3. Ties back to the UnderCover project so the notes reinforce the build.

## Source material (already extracted to `docs/notes/_extracted/`)

15 slide decks + 3 handout PDFs:

| Week | Decks | Handout |
|---|---|---|
| Week 1 | W1D1 Path to FDE · W1D2 Frontier LLMs & Agents · W1D3 Coding Agents & ADLC · W1D4 Open-Source/Local/Token Cost · W1D5 Harness Engineering | Week 1 Handout |
| Week 2 | W2D1 Architecture/Evals/Observability · W2D2 Agentic RAG/MCP/Memory · W2D3 Durable State & HITL · W2D4 Agent Swarms · W2D5 Self-Improvement/RSI | Week 2 Handout |
| Week 3 | W3D1 AI Solutions Architect · W3D2 Security/Guardrails/API Gateways · W3D3 Context Layer & Integrations · W3D4 Production Deployment · W3D5 Capstone | Week 3 Handout |

(The slides were extracted with `python-pptx`; text, tables and speaker notes are
captured in `docs/notes/_extracted/`. These are working files, not deliverables.)

## Output structure

```
docs/notes/summary-and-examples/
├── README.md              index + how to read these notes
├── week-1/
│   ├── W1D1-path-to-fde.md
│   ├── W1D2-frontier-llms-and-agents.md
│   ├── W1D3-coding-agents-and-adlc.md
│   ├── W1D4-open-source-local-token-cost.md
│   ├── W1D5-harness-engineering.md
│   └── week-1-summary-sheet.md        (from the handout)
├── week-2/
│   ├── W2D1-architecture-evals-observability.md
│   ├── W2D2-agentic-rag-mcp-memory.md
│   ├── W2D3-durable-state-and-hitl.md
│   ├── W2D4-agent-swarms.md
│   ├── W2D5-self-improvement-rsi.md
│   └── week-2-summary-sheet.md
└── week-3/
    ├── W3D1-ai-solutions-architect.md
    ├── W3D2-security-guardrails-api-gateways.md
    ├── W3D3-context-layer-and-integrations.md
    ├── W3D4-production-deployment.md
    ├── W3D5-capstone.md
    └── week-3-summary-sheet.md
```

18 content files + 1 index = 19 markdown files.

## Template for each day's note

Each `W*D*-*.md` follows a consistent structure:

```
# W<week>D<day> — <Title>

> One-line framing of the day.

## Learning objectives
What you can do by the end of the day (from the "Taking stock" slide).

## Key concepts
The main ideas, definitions and quotes, organised by the deck's own sections.
Diagrams rendered as text/tables or fenced ASCII where useful.

## Best-practice example(s)
One to three examples (clear and useful, no filler) that apply the concepts correctly,
adapting the repo artifacts listed in the table above. Code in fenced blocks with the
language tag. Each example says what it shows, which repo file it builds on, and why
it's the recommended approach.

## UnderCover connection
How this day maps onto the UnderCover build (the product brief / branch for the day),
with links to the real files it touches (`agent/main.py`, `context/`, `data/`, etc.).

## Pitfalls & best practices
A short checklist of do / don't drawn from the slides and general best practice.

## References
The deck and handout this note draws from.
```

## Decisions (confirmed with the student)

- Keep the extracted text in `docs/notes/_extracted/` as reference — do not delete it.
- Examples: **1–3 per note**, each clear and useful (no filler variations).
- Note language: **English**.

## Examples are grounded in what the repo already has

Rather than inventing APIs, every example reuses or adapts real artifacts that are
already in this repo. Confirmed anchors (read from the repo on `main`):

| Subject (day) | Repo artifact to adapt / reference |
|---|---|
| Agent loop, tools, `create_agent`, OpenRouter, model selection, reasoning effort | `agent/main.py` — the real `create_agent` + `ChatOpenAI(base_url=OPENROUTER_BASE_URL)` + `@tool` + `MODEL_NAME` pattern |
| Frontier LLMs, structured output, API calls | `labs/week1day2.ipynb`, `agent/main.py` |
| Coding agents & ADLC, AGENTS.md, process | root `AGENTS.md`, `docs/PROCESS.md`, `docs/CODE_STANDARDS.md`, `lefthook.yml`, `pyproject.toml` (ruff/pytest config) |
| Open-source/local/token cost | `labs/week1day4*.ipynb`, `MODEL_NAME=openrouter/free`, `ollama` dep |
| Harness engineering | `labs/week1day5_lab1.ipynb` (Claude Agent SDK), `labs/week1day5_lab2.ipynb` (Deep Agents), `labs/week1day5_product_HARNESS.md` |
| Evals & observability | `data/evals/` answer key, `langfuse` dep, `labs/week2day1*.ipynb` |
| Agentic RAG / MCP / memory | `labs/week2day2*.ipynb`, `langchain-mcp-adapters` dep |
| Durable state & HITL | `labs/week2day3_product_DURABLE.md`, `langgraph-checkpoint-postgres`, Supabase, the `payout_approval_limit` sign-off rule in `data/company.json` / `docs/SPEC.md` |
| Agent swarms | `labs/week2day4_product_SWARM.md`, `labs/week2day4*.ipynb` |
| Self-improvement / RSI | `labs/week2day5_product_IMPROVE.md` |
| Security / guardrails / gateways | `labs/week3day2_product_SECURE.md`, `data/security/`, `UNDERCOVER_API_KEY` |
| Context layer & integrations | `context/*.yaml` + `context/*.md` (data dictionary, glossary, plans, claim rules, policy wording, claims manual), `labs/week3day3_product_CONTEXT.md` |
| Production deployment / AgentCore Runtime | `labs/week3day4_product_RUNTIME.md`, `setup/setup_week3day4/`, `mangum`/Lambda, `boto3` |
| Capstone / Copilot | `labs/week3day5_product_COPILOT.md` |

Business numbers used in examples come from real files: `data/company.json`
(`payout_approval_limit: 1000`, 90-day filing window, etc.) and
`context/claim_rules.yaml` — so examples match the product exactly.

## Approach & conventions

- **Accuracy first:** concepts come from the extracted slides and handouts; code
  examples adapt the repo artifacts above. Where a slide shows code (e.g. the W1D5
  `ClaudeAgentOptions` / `create_deep_agent` snippets), I expand it into a complete,
  idiomatic example consistent with `agent/main.py` and the repo's stack.
- Examples follow the repo's **own standards**: ruff lint rules and the `create_agent`
  / OpenRouter / `@tool` conventions already in `agent/main.py`.
- Where an exact API detail isn't shown on a slide or in the repo, I keep the example
  conceptually correct and note the simplification rather than present an unverified
  signature as fact.
- **No product code is changed.** This is a docs-only task under `docs/notes/`.
  Examples are illustrative snippets inside the markdown, not edits to `agent/` etc.
- Plain markdown, relative links between notes, language-tagged code blocks. Each note
  links back to the real repo files it adapts.

## Build order

1. Create `summary-and-examples/README.md` (index).
2. Week 1: 5 day notes + summary sheet.
3. Week 2: 5 day notes + summary sheet.
4. Week 3: 5 day notes + summary sheet.
5. Cleanup: remove the temporary `_extract_slides.py` script. Keep `_extracted/`
   (per your instruction) and keep `PLAN.md` as the record of this task.
```
