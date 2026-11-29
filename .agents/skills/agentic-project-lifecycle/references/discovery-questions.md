# Discovery question bank

Ask the questions whose answers you don't already have. Prefer asking over assuming.
Capture the answers into the plan (`assets/PLAN_TEMPLATE.md`). Don't dump the whole list on
the user at once — ask the few that matter for the current phase, then move on.

## The committee's three questions (ask on every project, before anything ships)

Push for **specific** answers; a vague answer is a gap to close, not an answer.

**Data**
- Exactly what data is sent to the model/provider? Which fields, and is any of it personal?
- Is it minimised to only what the task needs? Can anything be redacted or tokenised?
- Encrypted in transit and at rest? Which provider, and is it vetted (SOC 2 / audit)?
- Is the "do not train on our data" setting on?

**Autonomy**
- What can the agent do with no human checking it?
- What's the threshold (amount, confidence, risk) above which a human must approve?
- How is it monitored — traces, alerts, an audit trail?

**Accountability**
- Who is the accountable owner when it gets something wrong?
- What's the plan when errors recur (not just one-offs)?
- Who signs off at each phase?

## Phase 0 — Is an agent the right tool?

- What is the business problem, stated as a number you could move?
- What does it cost today (time, money, errors)?
- What's the simplest non-agent solution (rules, a script, one LLM call, existing
  software), and why isn't it enough?
- Is the goal automation, acceleration or differentiation?

## Phase 1 — Discovery

- Who is the business sponsor? Who will own it after handover?
- What are the success criteria, in business terms?
- What's the baseline to beat, and how is it measured today?
- What ground-truth data exists, and can we hold some of it out for evaluation?
- What does each kind of mistake cost the business? Are some far worse than others?

## Phase 2 — Design

- What judgment must the model make vs. what rules are deterministic (and belong in code)?
- Can one agent and one workflow do it? What specific number would justify a second agent?
- What data, systems and documents must it reach?

## Phase 3 — Harness

- What tools does it need, and what is the narrowest scope for each?
- Does it need retrieval? Over what corpus? One-shot or agent-driven search?
- Are any tools someone else's (MCP) vs. your own (a plain tool call)?
- Does it need memory across sessions? Which kind, and does an eval justify it?

## Phase 4 — Evaluation

- What metric(s) define success, and what's the target vs. the baseline?
- What's the held-out set, and who guarantees the agent never sees it?
- What's the cost matrix (the cost of each mistake type)?
- How many repeats per run to see past LLM noise?

## Phase 5 — Durable state & HITL

- How long can a run take? What happens if it crashes mid-way?
- Which actions are side effects (payments, sends, writes) that must be idempotent and in
  their own step?
- Exactly when should it pause for a human (limit / confidence / irreversibility)?
- What does the human see, and what can they do (approve / reject / change)?

## Phase 6 — Security

- Does it touch private data? What, and whose?
- Does it ingest untrusted content (user text, web, email, tool output)?
- Can it communicate externally (web, messaging, a wide API)? — if all three, you have the
  lethal trifecta; which leg can you remove?
- How are users authenticated, and is the agent authorized only to what the user may do?
- What guardrail layers exist (model check, gateway policy, app limit)?

## Phase 7 — Deploy & govern

- Where will it run, and why that option over the others?
- What's the autonomy map (allow / approve-first / prohibited) per action?
- What's the budget, and where do the spend alerts go?
- What regulation or policy applies?

## Phase 8 — Handover & adoption

- Who operates it, and what's in the runbook?
- How do the agreed evals keep running after handover?
- What's the training and adoption plan, and who sponsors it?
- How is usage made transparent to the people affected?
