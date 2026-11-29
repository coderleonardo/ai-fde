# A Framework for Building Agentic AI Projects

A practical, reusable playbook for taking an agentic AI project from an idea to production
— the decisions, guardrails and checks that apply to **any** such project, not just this
one. It's distilled from building **UnderCover** (a fictional travel insurer's claims
platform and claim agent) through the course *"AI FDE: The Forward Deployed Engineer &
Agentic AI Architect"* by Ed Donner, which this repo accompanies.

Use the phases below as a checklist. Each links to a detailed note in
[`docs/notes/summary-and-examples/`](docs/notes/summary-and-examples/) with diagrams and
worked examples from this build. To start a new project from this repo, see
[Use this repo as a template](#use-this-repo-as-a-template); to have a coding agent apply
the framework for you, use the
[`agentic-project-lifecycle`](.agents/skills/agentic-project-lifecycle/) skill.

> Attribution: the course, the UnderCover project and the original material are Ed Donner's
> ([curriculum](https://edwarddonner.com/curriculum) ·
> [resources](https://edwarddonner.com/2026/10/14/ai-fde-the-forward-deployed-engineer-agentic-ai-architect/) ·
> [LinkedIn](https://www.linkedin.com/in/eddonner/)). My build, my notes and the skill are
> MIT-licensed; the course material is not (see [LICENSE](LICENSE)).

---

## The one-page framework

| Phase | The question to answer | Do this |
|---|---|---|
| **0. Is an agent the right tool?** | Is there a *measurable* business problem? | Try solving it **without** an LLM/agent first. Avoid "an Agent for X". |
| **1. Discovery** | What does success look like? | Name a sponsor and owner; define **evals, a baseline and success criteria** up front. |
| **2. Design** | What's the smallest thing that works? | **One agent, one workflow.** Put business logic in **code**, judgment in the model. Add agents only when a number improves. |
| **3. Build the harness** | What does the model need around it? | Tools, context, state, permissions, observability — the harness, not just the prompt. |
| **4. Evaluate** | Is it accurate, not just plausible? | Score against held-out ground truth with a **cost matrix**; trace every run. |
| **5. Make it durable** | What happens when it crashes or needs a human? | Checkpoint state; put side effects in their own step; **human-in-the-loop** above a risk threshold. |
| **6. Secure it** | How could this leak data or be abused? | Break the **lethal trifecta**; least-privilege tools; auth + authorization; guardrails in layers. |
| **7. Deploy** | Where does it run, and who owns it? | Pick a runtime by trade-offs; set autonomy per action by risk; budget + alerts. |
| **8. Hand over** | Can the client run it without me? | Ownership, runbook, ongoing evals; training, sponsorship, transparency. |

---

## The principles, phase by phase

### 0–2 · Scope, discovery and design

- **Start from a measurable problem, and a non-agent baseline.** The bar rises from
  *automation* (cheaper) to *acceleration* (faster) to *differentiation* (new things).
- **Three traps to avoid:** the "Agent for X" with no problem; mirroring human org charts
  with agents; and trusting **plausible** output as **accurate** — measure it.
- **Business logic belongs in code.** The model makes judgment calls; deterministic rules
  (limits, maths, calculations) live in a tool, not the prompt.
- **Prioritise:** data science → system design → agent architecture.
- Notes: [W2D1 architecture & evals](docs/notes/summary-and-examples/week-2/W2D1-architecture-evals-observability.md),
  [W3D1 solutions architect](docs/notes/summary-and-examples/week-3/W3D1-ai-solutions-architect.md).

### 3 · The harness

- An **agent = LLM + tools + loop + a goal**. Everything around the model (context,
  workflow, state, sub-agents, permissions, observability) is the *harness*, and it's
  where most of the engineering is.
- Give retrieval its own tools (agentic RAG); use **MCP** to reuse others' tools, a plain
  tool call for your own; add long-term **memory** only when evals justify it.
- Notes: [W1D5 harness engineering](docs/notes/summary-and-examples/week-1/W1D5-harness-engineering.md),
  [W2D2 RAG, MCP & memory](docs/notes/summary-and-examples/week-2/W2D2-agentic-rag-mcp-memory.md).

### 4 · Evaluation and observability

- **Evals first:** define them in discovery, measure them at handover. Score against
  **held-out** ground truth so you don't overfit.
- Weigh mistakes by their **real cost** (a cost matrix), not just accuracy; track
  **Cohen's kappa**, precision/recall and straight-through rate. Repeat runs — LLMs are
  noisy.
- **Trace everything** (e.g. Langfuse): tokens, cost, latency, per-run scores.
- Note: [W2D1 architecture, evals & observability](docs/notes/summary-and-examples/week-2/W2D1-architecture-evals-observability.md).

### 5 · Durable state and human-in-the-loop

- Long-running agents fail; design for it. **Checkpoint state** every step (LangGraph),
  make actions **idempotent**, and put side effects (payments, sends) in their **own node**
  so a resume never repeats them.
- **Ask a human** above a limit, on low confidence, or before anything irreversible — and
  *not* for routine cases (decision fatigue). Record who decided, when, and what they saw.
- Notes: [W2D3 durable state & HITL](docs/notes/summary-and-examples/week-2/W2D3-durable-state-and-hitl.md),
  [W2D4 agent swarms](docs/notes/summary-and-examples/week-2/W2D4-agent-swarms.md).

### 6 · Security and guardrails

- **The lethal trifecta** (Simon Willison): danger when **private data** + **untrusted
  content** + **external communication** meet. Remove any one leg to break the attack.
- **Least privilege:** scope each tool narrowly; a wide, data-returning or money-moving API
  is two legs of the trifecta by itself.
- **Auth ≠ authorization** (who vs. what). Layer guardrails: model check → gateway policy →
  app limit. Treat all tool output and ingested text as untrusted.
- Note: [W3D2 security, guardrails & gateways](docs/notes/summary-and-examples/week-3/W3D2-security-guardrails-api-gateways.md).

### 7 · Deploy and govern

- **Where it runs** is a trade-off: your own infra (full control) · a managed runtime
  (memory/identity built in) · the model lab's harness (least control). Pick deliberately.
- **Autonomy per action, by risk:** an explicit *allow / approve-first / prohibited* map,
  in config, not a vibe in the prompt. A **human is always accountable** — never the model.
- Set a **budget with alerts**; cloud has no hard cap.
- Note: [W3D1 solutions architect](docs/notes/summary-and-examples/week-3/W3D1-ai-solutions-architect.md).

### 8 · Handover and adoption

- Goal: **the client can run it without you.** Hand over ownership, escalation, a runbook,
  and evals that keep running. Win adoption with training, sponsorship, demonstrated
  accuracy and transparency.

### The committee's three questions (ask on every project)

Before any risk/compliance sign-off, have **specific** answers to:

1. **Data** — exactly what leaves your systems, minimised, encrypted, vendor vetted
   (SOC 2, no-training setting)?
2. **Autonomy** — what runs unattended, above what threshold, monitored how?
3. **Accountability** — who owns errors, and what's the plan when they recur?

Full checklist in [W3D1](docs/notes/summary-and-examples/week-3/W3D1-ai-solutions-architect.md#the-committees-three-questions-a-reusable-checklist).

---

## Use this repo as a template

The repo is a template by convention, not a generator: you copy it, keep the parts that
work for any agentic project, rewrite the parts that describe UnderCover, and delete the
course material.

### What to keep, rewrite or remove

| Part | What it is | For a new project |
|---|---|---|
| `.agents/skills/agentic-project-lifecycle/` | The Agent Skill: discovery questions, phase gates, plan template, code patterns | **Keep as is.** Your coding agent uses it to run the framework |
| `docs/PROCESS.md`, `docs/CODE_STANDARDS.md` | How to plan, build and review; how to write the code | **Keep**, adjust any rules that don't fit |
| `lefthook.yml`, `package.json` scripts, `pyproject.toml`, `eslint.config.js`, `tsconfig.json`, `playwright.config.ts` | The quality gate: format, lint, types, tests and end-to-end tests on every commit | **Keep** |
| `monitor.py`, `tools/` (`aws-emulator-setup.md` and its scripts, the llmfit Docker files) | AWS spend monitor; running AWS locally on an emulator | **Keep** if you deploy to AWS |
| `AGENTS.md` | What a coding agent reads first | **Rewrite** for your project, keeping its shape: the context, the "start here" reading list, the agent's role, the build cycle |
| `docs/SPEC.md`, `docs/BRAND.md`, `docs/TECH_STACK.md`, `docs/STATUS.md` | UnderCover's requirements, look, stack and status | **Rewrite**: the human writes `SPEC.md` and `BRAND.md`; adapt `TECH_STACK.md`; reset `STATUS.md` |
| `docs/<BRIEF>.md` + `docs/PLAN_<BRIEF>.md` | UnderCover's per-build briefs and plans | **Remove**; keep one pair as an example of the format if useful |
| `src/undercover/backend/`, `src/undercover/agent/`, `src/undercover/dashboard/`, `src/undercover/e2e/` | The UnderCover implementation (FastAPI, LangGraph, React/Vite, Playwright) | **Reference or starting point**: keep the stack and structure, replace the domain code |
| `docs/notes/summary-and-examples/` | My study notes | **Optional**: keep as a reference |
| `labs/`, `data/`, `context/`, `setup/`, `guides/`, `assets/`, `docs/notes/_extracted/` | Ed Donner's course material | **Remove.** It belongs to the course and isn't covered by this repo's license |

### Starting a new project

1. **Copy the repo.** Use GitHub's "Use this template" (enable *Template repository* in the
   repo's settings first) or clone it and point `origin` at a new repository.
2. **Remove the course material** listed above, and the UnderCover briefs and plans.
3. **Rewrite `AGENTS.md`** for your project. Keep the "start here" list pointing at your
   `docs/` files and the skill.
4. **Write the foundation documents.** The human writes `SPEC.md` (what the business needs)
   and `BRAND.md`. Adapt `TECH_STACK.md`; keep `PROCESS.md` and `CODE_STANDARDS.md`; start
   `STATUS.md` as a stub.
5. **Plan the first build from the spec.** Ask your coding agent to "plan the pilot": with
   the skill, it runs discovery, writes `docs/PLAN.md` and stops for your approval. Approve
   it, then ask it to "implement the plan". `npm run check` and the pre-commit hook keep
   every phase honest.
6. **Add one capability per build.** For each later build, the human writes a brief
   `docs/X.md`, the agent writes `docs/PLAN_X.md`, the human approves, the agent
   implements and updates `STATUS.md`. UnderCover's order is a good default, each build
   relying on the ones before: harness → durable state and human-in-the-loop → swarm →
   self-improvement → security → context and memory → runtime deployment → copilot.

```mermaid
flowchart LR
  S[Foundation docs<br/>SPEC, BRAND, TECH_STACK,<br/>PROCESS, CODE_STANDARDS] --> P[Pilot<br/>SPEC to PLAN.md]
  P --> A{Human approves}
  A --> I[Implement in phases<br/>update STATUS.md]
  I --> B[Next brief X.md]
  B --> Q[PLAN_X.md]
  Q --> A
```

---

## This repo as the worked example

The framework above is applied end-to-end in this codebase:

- **Product** — `src/undercover/backend/` (FastAPI + SQLite/Supabase), `src/undercover/dashboard/` (React/Vite/TS),
  `src/undercover/agent/` (claim agent, swarm dispatcher, improver on LangGraph), `src/undercover/e2e/` tests.
- **The skill** — [`.agents/skills/agentic-project-lifecycle/`](.agents/skills/agentic-project-lifecycle/):
  the framework packaged as an [Agent Skill](https://agentskills.io) for coding agents,
  with its own README, MIT license and test prompts.
- **Labs** — `labs/`, the course notebooks per day (several adapted to the **Groq API** via
  `labs/week1day2_groq.py`), plus `labs/week2day2_challenge.py` (a retrieval sub-agent
  called as a tool).
- **Study notes** — [`docs/notes/summary-and-examples/`](docs/notes/summary-and-examples/):
  one page per day with concepts, Mermaid diagrams and worked examples.
- **Project documents** — `docs/` holds the foundation documents (spec, brand, tech stack,
  code standards, process, status) and, for each build, a brief and its plan
  (`HARNESS.md` + `PLAN_HARNESS.md`, `DURABLE.md` + `PLAN_DURABLE.md`, …).

### Running it

See [setup/INSTRUCTIONS.md](setup/INSTRUCTIONS.md). In short: `uv sync` (Python),
`npm install` (dashboard), keys in a gitignored `.env`. `npm run dev` runs the stack;
`npm run check` runs lint/type/tests. For the Groq labs, add `GROQ_API_KEY` and set
`GROQ_MODEL` to a model Groq currently serves. About $10 of API spend is typical, with a
free route for most of it (`free` labs; Render for Week 3's AWS); `uv run monitor.py` shows
AWS spend.
