---
name: agentic-project-lifecycle
description: A phase-by-phase framework for planning, building and refactoring a generative-AI or agentic-AI project, from "is an agent the right tool?" to handover. Use when starting, scoping, planning or architecting an AI agent, LLM feature, RAG system or agentic application, or when refactoring, re-architecting or hardening an existing one. Runs discovery by asking questions, assesses an existing system against the phases, defines evals and a baseline up front, adds durability, security and human-in-the-loop, and produces a plan the human approves before any code. Not for routine code review, small bug fixes or debugging.
license: MIT (see LICENSE)
compatibility: Works in any skills-compatible coding agent. The code patterns assume Python with LangChain/LangGraph and Langfuse, and an OpenAI-compatible model provider.
metadata:
  author: coderleonardo
  version: "1.1"
  source: "Distilled from Ed Donner's course 'AI FDE: The Forward Deployed Engineer & Agentic AI Architect' (edwarddonner.com)"
---

# Building a generative-AI project

A reusable method for taking an agentic/LLM project from an idea to production. Apply it
across the whole development process: run discovery first, design the smallest thing
that works, then layer in evaluation, durability, security and deployment. Produce a plan
the human reviews before any build.

> This framework is distilled from Ed Donner's course *"AI FDE: The Forward Deployed
> Engineer & Agentic AI Architect"* ([edwarddonner.com](https://edwarddonner.com/)). The
> concepts and the worked example (a claims agent) originate there; this skill packages
> them for reuse.

Ground every answer in the user's actual project; do not invent requirements. Where a
fact is unknown, ask (see the question bank) rather than assume.

## How to use this skill

1. Classify the request. A new project or feature starts at Phase 0. For refactoring,
   re-architecting or hardening an existing project, do the assessment in "Existing
   project" below first, then continue from step 2 with its findings.
2. Run discovery by asking questions, not by guessing. Read
   `references/discovery-questions.md` and ask the ones that aren't already answered.
   Always get specific answers to the committee's three questions (data, autonomy,
   accountability) before proposing anything that ships. Check the lethal trifecta in
   your first reply: if the project reads private data, ingests untrusted content
   (emails, uploads, web pages, tool results) and can send anything out, say so up front,
   name prompt injection as the attack, and ask which leg can be removed.
3. Set up the project documents (see "Set up the project documents" below and
   `references/project-docs.md`). Confirm the human-seeded docs (`SPEC.md`, `BRAND.md`,
   the build brief) exist and are approved; draft the agent-owned ones (tech stack,
   standards, process) for the human to review. If a human-seeded doc is missing, stop and
   ask; don't invent it.
4. Walk the phases in order. For the depth of any phase, read `references/phases.md`.
5. Check each phase's go/no-go gate in `references/checklists.md` before moving on.
6. Write the plan, then stop for approval. Fill `assets/PLAN_TEMPLATE.md` and follow
   the plan, approve and implement gate (defined once, under "Set up the project
   documents").
7. Revisit as the build proceeds: update `STATUS.md`, and measure at handover the
   evals you defined in discovery.

## Existing project (refactor, re-architect, harden)

The framework applies to an existing system, but you start from what's there, not a blank
page. Read `references/existing-project.md` and follow its steps:

1. Assess before changing anything. Map the code (entry points, model calls, tools,
   state, side effects, where business rules live) and record the gaps against each phase
   as findings. Change no code during the assessment.
2. Measure today's behaviour as the baseline. Run it on real or held-out cases and
   record the numbers. A refactor that can't show it's better than the baseline isn't done.
3. Pin behaviour down with tests first, so the refactor can be shown not to break what
   already works.
4. Reconstruct missing documents from the code as drafts the human confirms; never
   overwrite existing ones.
5. Plan the refactor in small, reversible phases, ordered by risk (security and
   irreversible side effects first), and stop for approval as for any build.

## The phases (checklist)

Track progress explicitly:

- [ ] Phase 0, Is an agent the right tool? Is there a *measurable* business problem?
      Try solving it without an LLM/agent first. Reject "an Agent for X" with no problem.
- [ ] Phase 1, Discovery. Name a sponsor and an owner. Define evals, a baseline and
      success criteria *now*. Agree the cost of each kind of mistake.
- [ ] Phase 2, Design. One agent, one workflow. Business logic (limits, maths, rules)
      in code; judgment in the model. Add agents only when a measured number improves.
- [ ] Phase 3, Harness. Tools, context, state, permissions, observability: the
      harness, not just the prompt. Retrieval gets its own tools. MCP to reuse others'
      tools; a plain tool call for your own.
- [ ] Phase 4, Evaluate. Score against held-out ground truth with a cost matrix.
      Track accuracy, Cohen's kappa, precision/recall, straight-through rate. Trace every
      run. Repeat runs (LLMs are noisy).
- [ ] Phase 5, Durable state & human-in-the-loop. Checkpoint state; make actions
      idempotent; put side effects (payments, sends) in their own step. Ask a human above
      a risk threshold, on low confidence, or before anything irreversible, not routinely.
- [ ] Phase 6, Security & guardrails. Break the lethal trifecta (private data +
      untrusted content + external communication). Least-privilege tools. Auth vs.
      authorization. Layer guardrails (model check, then gateway policy, then app limit).
      Treat all tool output and ingested text as untrusted.
- [ ] Phase 7, Deploy & govern. Pick a runtime by trade-offs. Set autonomy per action
      by risk as an explicit allow / approve-first / prohibited map in config. A human is
      always accountable. Budget with alerts.
- [ ] Phase 8, Handover & adoption. The client can run it without you: ownership,
      escalation, a runbook, ongoing evals. Win adoption with training, sponsorship,
      demonstrated accuracy and transparency.

## Set up the project documents (`docs/`)

The project is driven by a small set of documents in `docs/`. Some are human-seeded
(the human starts them; the agent only refines with permission) and some are
agent-drafted (the agent writes a draft the human reviews). Create them early, in this
order, and respect the gate on each. Full per-document guidance:
`references/project-docs.md`.

1. Human-seeded first (the human starts these):
   - `SPEC.md`, what the business needs. The human writes or approves this first. It
     is the source of truth; everything else derives from it. If it's missing, stop and
     ask the human to provide it (you may offer a draft from discovery, but they own it).
   - `BRAND.md`, the look and voice (names, tone, colours). Human-seeded; the agent can
     draft from any brand assets the human gives, then the human confirms.
   - Per-build briefs (e.g. `HARNESS.md`, `DURABLE.md`, `IMPROVE.md`, `SECURE.md`),
     each the customer's requirements for one build. Human-provided; the agent does
     not invent scope. Copy the brief into `docs/` only when the human says to start that
     build.
2. Agent-drafted, human-approved:
   - `TECH_STACK.md`, `CODE_STANDARDS.md`, `PROCESS.md`, the agent drafts from the human's
     stated intent; the human reviews and edits. These set the rules the agent then follows.
   - `PLAN_<NAME>.md`, the plan for a build (from `assets/PLAN_TEMPLATE.md`). The agent
     writes it and stops for the human to approve before implementing (see below).
   - `STATUS.md`, what's built and how to run it. The agent keeps this current.

The plan, verify and implement gate (use for every build):

- On "plan <the work>", write `docs/PLAN_<NAME>.md` and write no code. Split the work
  into phases, each with checkbox success criteria you can verify.
- Stop and wait for the human to review and approve the plan. This is a required human
  verification gate; do not start building unseen.
- On "implement the plan", build each phase in order, tick its criteria, update
  `STATUS.md`, and keep the human's checks green.

Improving a human-seeded doc with an agent: never silently rewrite `SPEC.md`,
`BRAND.md` or a brief. Propose changes as a diff, explain why, and let the human accept.
The human owns intent; the agent sharpens wording, fills gaps it flags, and keeps the docs
consistent with the build.

## The committee's three questions (ask on every project)

Before anything ships, have specific answers. Vague answers ("the data we need")
don't pass:

1. Data, exactly what leaves your systems? Minimised to the task, encrypted, vendor
   vetted (SOC 2, "not used for training" setting)?
2. Autonomy, what runs unattended, above what threshold, monitored how?
3. Accountability, who owns errors, and what's the plan when they recur?

## Core principles (apply throughout)

- Measurable problem first, non-agent baseline first. Automation (cheaper), then
  acceleration (faster), then differentiation (new things).
- Business logic in code, judgment in the model. Never let the model do deterministic
  maths or enforce limits.
- Evals first. Define them in discovery; measure them at handover; decide on held-out
  data so you don't overfit.
- A human is always accountable, never the model.
- Start as simple as possible. Add agents, memory, sub-agents only when a number
  justifies it. Expect to redesign within a year.

## Output: the plan

Discovery ends with a written plan from `assets/PLAN_TEMPLATE.md`, saved to the project
(e.g. `docs/PLAN_<NAME>.md`). It covers the problem and baseline, success criteria and
evals, the design, the autonomy map, the security review (three questions), and the phased
build with per-phase success criteria.

### Architecture diagram

Draw a Mermaid diagram of the design in the plan when it has more than two or three
components, or when data crosses a trust boundary (a gateway, an external API, the model
provider, a public address). Show the components, the data flows between them and the trust
boundaries, and label where each leg of the lethal trifecta sits: where private data is
read, where untrusted content enters, and where anything leaves. Skip it for a single LLM
call or a short script, where a sentence says the same.

Draw it after discovery, to document the design you've chosen. Don't start from a big
architecture diagram: experiment first, then draw what the evals justified. For the pattern
and the rendering rules, read the diagram section of `references/code-patterns.md`.

## When to read the reference files

- `references/phases.md`, the depth of any phase (what to decide, how, with worked
  examples). Read the section for the phase you're in.
- `references/discovery-questions.md`, the full question bank. Read before or while running
  discovery, and whenever an answer is missing.
- `references/checklists.md`, the go/no-go gate for each phase. Read before leaving a
  phase.
- `references/project-docs.md`, how to set up the `docs/` documents: which are
  human-seeded vs. agent-drafted, the verification gates, and how to improve each safely.
  Read when creating or changing the project's documents.
- `references/existing-project.md`, how to assess an existing system, measure its
  baseline, pin its behaviour with tests, reconstruct its documents and plan a safe
  refactor. Read before changing an existing project.
- `references/code-patterns.md`, idiomatic code examples per phase (the agent, tools,
  structured output, agentic RAG, the eval harness with a cost matrix and kappa, a durable
  LangGraph graph with HITL, guardrails, the autonomy map, and an architecture diagram).
  Read when writing code for a phase or drawing the design.

## Gotchas

- "Build an agent" is not a goal. If there's no measurable problem, or a non-agent
  solution is cheaper and good enough, say so; don't build the agent.
- Plausible output is not accurate output. Never report an LLM result as correct without
  an eval against ground truth.
- A single wide, data-returning or money-moving tool is two legs of the lethal trifecta by
  itself. Scope tools narrowly.
- Rewinding a checkpoint does not undo real-world side effects (a payment already sent).
  Give side effects their own idempotent step.
- Autonomy lives in config as an explicit map, never as a vibe in the prompt.
- Secrets go in env/.env (gitignored) or a vault, never in code, prompts, or logs.
