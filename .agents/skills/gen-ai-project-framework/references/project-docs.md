# Project documents (`docs/`)

The documents in `docs/` drive the whole build. This file says, for each: **who starts
it**, the **human-verification gate**, and **how to improve it with an agent** without
taking ownership away from the human.

Two rules apply everywhere:

- **Human-seeded docs capture intent.** The agent never silently rewrites them. Propose
  changes as a diff, explain why, and let the human accept.
- **Agent-drafted docs capture how we'll work.** The human reviews and can edit; once
  agreed, the agent follows them.

## Create them in this order

| # | Document | Who starts it | Gate before it's used |
|---|---|---|---|
| 1 | `SPEC.md` | **Human** (agent may draft from discovery) | Human approves — it's the source of truth |
| 2 | `BRAND.md` | **Human** (agent drafts from brand assets) | Human confirms names, tone, colours |
| 3 | `TECH_STACK.md` | Agent drafts from the human's stated intent | Human reviews |
| 4 | `CODE_STANDARDS.md` | Agent drafts; human sets any hard rules | Human reviews |
| 5 | `PROCESS.md` | Agent drafts the plan→build→review flow | Human reviews |
| 6 | per-build brief (`HARNESS.md`, …) | **Human provides** (don't invent scope) | Human says "start this build" |
| 7 | `PLAN_<NAME>.md` | Agent writes from the brief + `assets/PLAN_TEMPLATE.md` | **Human approves before any code** |
| 8 | `STATUS.md` | Agent maintains | Kept current as the build proceeds |

Adapt the names to the project; the **ownership and the gates** are the point, not the
exact filenames.

## Human-seeded documents

These hold the customer's intent. The human starts them; the agent assists.

### `SPEC.md` — what the business needs
- **Starter:** the human. If it's missing, **stop and ask** — offer a draft built from the
  discovery answers, but the human owns and approves it. Nothing downstream is valid until
  the spec is agreed.
- **Improve with an agent:** the agent may tighten wording, surface contradictions, and
  flag gaps as questions — always as a proposed diff the human accepts. The agent does not
  add scope or change a requirement on its own.

### `BRAND.md` — the look and voice
- **Starter:** the human (product name, tone, colours, any existing brand). The agent can
  draft from assets the human provides.
- **Improve with an agent:** the agent keeps the brand consistent across the UI and copy,
  and proposes refinements; the human confirms anything that changes identity.

### Per-build briefs — the requirements for one build
- Examples: `HARNESS.md`, `DURABLE.md`, `SWARM.md`, `IMPROVE.md`, `SECURE.md`,
  `CONTEXT.md`, `RUNTIME.md`, `COPILOT.md`. Each is one build's requirements.
- **Starter:** the human provides the brief (or copies it in) when that build begins. The
  agent **does not invent** a brief or build ahead of what the human has asked for.
- **Improve with an agent:** the agent may ask clarifying questions and note ambiguities,
  but the brief's scope is the human's to set.

## Agent-drafted documents (human-reviewed)

### `TECH_STACK.md`, `CODE_STANDARDS.md`, `PROCESS.md`
- **Starter:** the agent drafts from the human's stated intent (language, framework, how we
  work). The human reviews and edits; hard rules (security, licensing) are the human's.
- Once agreed, the agent **follows** these — they constrain every later build.

### `PLAN_<NAME>.md` — the plan for a build
- **Starter:** the agent, from the brief and `assets/PLAN_TEMPLATE.md`.
- **Gate (required):** writing the plan produces **no code**. Split the work into ~5–6
  phases, each with checkbox success criteria the agent can verify (tests, commands and
  their output, pages checked). The last phase is a review of the whole build. **Then stop
  and wait for the human to approve the plan.** Only on an explicit "implement the plan"
  does the agent build — each phase in order, ticking criteria, keeping checks green.

### `STATUS.md` — what's built and how to run it
- **Starter:** the agent; kept current after each phase. It's the handover-ready snapshot.

## The flow, end to end

1. Discovery (the question bank) → draft/approve **SPEC.md** (+ **BRAND.md**).
2. Agent drafts **TECH_STACK / CODE_STANDARDS / PROCESS** → human reviews.
3. Human provides a **brief** for the first build.
4. Agent writes **PLAN_<NAME>.md** → **human approves** → agent implements in phases.
5. Agent updates **STATUS.md**; repeat 3–5 per build; measure the evals at handover.

## Gotcha

If any human-seeded document (spec, brand, a brief) is missing or vague, that is a
**stop-and-ask**, not a guess. Building on an assumed requirement is the most expensive
mistake to unwind later.
