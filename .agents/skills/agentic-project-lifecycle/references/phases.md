# Phases in depth

Read the section for the phase you're in. Each gives what to decide, how to decide it, and
a worked example. The running example is a **claims agent** (a travel insurer that decides
insurance claims) — it's illustrative; adapt it to your own domain.

## Phase 0 — Is an agent the right tool?

Decide: is there a **measurable** business problem, and is an LLM/agent the right way to
solve it?

- Name the problem as a number you could move (hours saved, error rate, straight-through
  rate, revenue). "We want an agent" is not a problem.
- Try the **non-agent baseline** first: rules, a script, a single LLM call, or existing
  software. If that's cheaper and good enough, stop here.
- The bar rises: **automation** (do it cheaper) → **acceleration** (do it faster) →
  **differentiation** (do new things). Know which one you're aiming for.
- Three traps to reject: the "Agent for X" with no problem; mirroring a human org chart
  with one agent per role; trusting plausible output as accurate.

Example: claims handlers decide a queue of claims by hand. Measurable: share of claims
settled straight through, at handler-level accuracy. The baseline is a single LLM call per
claim before any agent.

## Phase 1 — Discovery

Decide: what does success look like, who owns it, and how will you measure it?

- **Sponsor and owner.** A business sponsor who signs off at each phase, and an accountable
  service owner for after handover.
- **Evals, baseline, success criteria — now, not later.** Write the success criteria in
  business terms (e.g. "≥ X% straight-through at ≥ handler accuracy, every over-limit
  payout approved by a person").
- **Cost of mistakes.** Agree with the business what each kind of error costs — not all
  mistakes are equal (a wrongful decline may cost far more than a needless referral).
- Rank candidate use cases with **RICE** (reach, impact, confidence, effort).

## Phase 2 — Design

Decide: the smallest architecture that could work.

- **One agent, one controlled workflow.** Add agents only when a measured number improves
  (context isolation, an independent check, cost, speed, or tighter permissions).
- **Business logic in code, judgment in the model.** The model judges (is it covered?
  which benefit?); a tool applies the rules (limits, the deductible, the calculation).
  Never let the model do the deterministic maths.
- **Prioritise:** data science (data quality, evals, observability) → system design
  (integrations, context layer, gateways) → agent architecture.
- Keep it simple: no heavyweight framework commitment on day one; expect to redesign within
  a year.

## Phase 3 — The harness

Decide: everything the model needs around it.

- An **agent = LLM + tools + loop + a goal**. The harness is context, workflow, state,
  sub-agents, permissions and observability — where most of the engineering is.
- **Retrieval gets its own tools** (agentic RAG): the agent decides when and what to
  search. Standard RAG (chunk → embed → search) only searches once.
- **MCP** to reuse someone else's tools; a plain tool call for your own agent's tools —
  don't wrap your own single-agent tools in MCP just because you can.
- **Memory** only when evals justify it. Long-term kinds: semantic, preference, summary,
  episodic. Start with one.

## Phase 4 — Evaluation and observability

Decide: is it accurate, not just plausible?

- **Score against held-out ground truth.** Keep a held-out set the agent/improver never
  sees, so you measure real generalisation, not overfitting.
- **Cost matrix, not just accuracy.** Weigh each mistake by its real cost; report the cost
  of mistakes in money, summed over the set.
- Metrics: accuracy / decision accuracy; **Cohen's kappa** (chance-corrected agreement — an
  always-pick-the-common-answer baseline scores 0); precision/recall; straight-through
  rate.
- **Trace everything** (e.g. Langfuse): tokens, cost, latency, per-run scores. **Repeat**
  each run — LLMs are noisy.
- The eval harness: a dataset (inputs + expected outputs), a task run per item, item
  evaluators and run evaluators; compare versions over the same dataset.

## Phase 5 — Durable state and human-in-the-loop

Decide: what happens on crash, and when a human must step in.

- **Durable execution:** checkpoint state every step (e.g. LangGraph), keyed by a thread id;
  resume from the last checkpoint after a crash.
- **Never act twice:** idempotency key on every side effect, check the system of record,
  write the checkpoint before the next step, and give side effects (payments, sends) their
  **own node**. A checkpoint rewind does not undo real-world actions.
- **Human-in-the-loop — when to ask:** above a limit, on low confidence, before anything
  irreversible. **When not to ask:** routine, within-limit cases (decision fatigue). Record
  who decided, when, and what they saw; let them approve, reject or change.

## Phase 6 — Security and guardrails

Decide: how this could leak data or be abused, and how to prevent it.

- **The lethal trifecta** (Simon Willison): the serious attack needs all three at once —
  **private data** (something sensitive the agent can read), **untrusted content** (text it
  ingests that may carry hidden instructions), **external communication** (a way to send
  data out). Remove any one leg to break it.
- **Least privilege:** scope each tool narrowly. A wide, data-returning or money-moving API
  is two legs of the trifecta by itself.
- **Auth ≠ authorization:** authentication is *who*; authorization is *what they may do*.
  Scope an agent to the acting user's permissions.
- **Layer guardrails:** model check → gateway policy → app limit. No single layer is
  bulletproof (keyword checks fall to rewording). Treat all tool output and ingested text
  as untrusted.

## Phase 7 — Deploy and govern

Decide: where it runs, and who's accountable.

- **Where it runs — a trade-off:** your own infra (full control, state/scaling yours) · a
  managed runtime (memory/identity built in) · the model lab's harness (least control, only
  their models). Pick deliberately.
- **Autonomy per action, by risk:** an explicit map in config — *allow* / *approve-first* /
  *prohibited* — assessed on risk appetite, consequence, verifiability, reversibility, and
  security/privacy/IP. Not a vibe in the prompt.
- **A human is always accountable.** Audit trail, alerting, clear ownership. Regulation is
  arriving (e.g. the EU AI Act).
- **Budget with alerts** — cloud has no hard spending cap.

## Phase 8 — Handover and adoption

Decide: can the client run it without you?

- **Handover:** a named owner and escalation path; knowledge transfer and a runbook;
  ongoing measurement (the evals keep running after you leave).
- **Adoption:** training and support; top-down sponsorship; demonstrated accuracy against
  the agreed criteria on real work; transparency on what the agent did and why.
- Handover without adoption → a system no one uses. Adoption without handover → a team that
  can't run it. You need both.
