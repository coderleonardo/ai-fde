# Existing project: assess, then refactor

Use this when the project already exists and the task is to refactor, re-architect or
harden it. The phases and gates are the same as for a new project; what changes is the
starting point. Do these steps in order and change no code until the plan is approved.

## 1. Assess the system as it is

Read the code and write down what's there. Don't fix anything yet.

- Entry points: how a run starts (CLI, API route, queue, schedule).
- Model calls: which models, where they're configured, and whether keys come from the
  environment.
- Tools: each tool's scope, and which ones read private data, take untrusted input or
  send anything out.
- State: where it's kept between steps, and whether a crash loses work.
- Side effects: payments, emails, writes. Are they idempotent? Are they in their own
  step?
- Business rules: limits, maths and thresholds. Are they in code or only in a prompt?
- Evals and tracing: is there a dataset with ground truth, a held-out set, traces?
- Docs: which of the project documents exist (see `project-docs.md`).

If the system has more than two or three components, draw a Mermaid diagram of it as it
is today, with the data flows and trust boundaries (see the diagram section of
`code-patterns.md`). It's the map the findings point at, and the plan's design diagram
later shows what changes.

Then go through `checklists.md` phase by phase and record each unchecked box as a
finding: what's wrong, where (file and line), the risk, and the phase it belongs to.

## 2. Measure the baseline

Before any change, run the current system on real or held-out cases and record the
numbers the success criteria use (accuracy, kappa, cost of mistakes, straight-through
rate, cost and latency per run). Repeat runs to see past LLM noise.

This baseline is what the refactor has to beat or match. If there's no ground truth yet,
building a small labelled set is the first task, not an optional extra.

## 3. Pin the current behaviour with tests

Write tests that capture what the system does today on the cases that matter, using stub
models so they're deterministic. They must pass before the refactor and after it. Where
the current behaviour is wrong, record it as a finding instead of encoding it in a test.

## 4. Reconstruct the documents

- If `SPEC.md` is missing, draft it from the code and the current behaviour and mark it
  as a draft for the human to confirm. Ask about anything the code can't tell you (the
  business problem, the success criteria, the cost of each mistake). Don't invent intent.
- Draft any missing agent-owned documents (`TECH_STACK.md`, `CODE_STANDARDS.md`,
  `PROCESS.md`, `STATUS.md`) from what the code actually does.
- Never overwrite an existing document. Propose changes as a diff for the human.

## 5. Plan the refactor

Write `docs/PLAN_<NAME>.md` from `assets/PLAN_TEMPLATE.md`, with the findings and the
baseline in sections 1–2. Then:

- Order the phases by risk: security gaps and unsafe side effects (non-idempotent
  payments, the lethal trifecta) first, then durability, then evals and design.
- Keep each phase small and reversible: one concern per phase, behind the pinning
  tests, committed on its own so it can be reverted.
- Give each phase checkbox criteria, including "the pinning tests still pass" and,
  where it applies, "the eval score is no worse than the baseline".
- Stop for approval before implementing.

## Gotchas

- Refactoring without a baseline turns "is it better?" into an opinion.
- Moving a business rule from the prompt into code changes behaviour on edge cases. Check
  it against the baseline cases, don't assume it's equivalent.
- Adding human-in-the-loop or checkpoints to a live system changes what runs mid-flight.
  Plan how in-progress work is handled when the change goes live.
- Don't rewrite everything in one phase because the plan is approved. Each phase stands on
  its own.
