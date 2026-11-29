# Go / no-go checklists

Before leaving a phase, confirm its gate. If any box is unchecked, stay in the phase or
raise it with the human — don't proceed silently.

## Phase 0 — Is an agent the right tool?
- [ ] The problem is stated as a measurable number.
- [ ] A non-agent baseline was considered and is not good enough on its own.
- [ ] It's clear whether this is automation, acceleration or differentiation.
- [ ] No sign of the three traps (Agent-for-X, org-chart agents, plausible-as-accurate).
- **No-go:** no measurable problem, or a simpler solution would do → don't build the agent.

## Phase 1 — Discovery
- [ ] A business sponsor and a post-handover owner are named.
- [ ] Success criteria are written in business terms.
- [ ] A baseline exists and is measured.
- [ ] Ground truth is available and a held-out slice is reserved.
- [ ] The cost of each mistake type is agreed with the business.
- **No-go:** no evals or success criteria defined → do not start building.

## Phase 2 — Design
- [ ] Deterministic rules are assigned to code/tools, judgment to the model.
- [ ] The design is one agent / one workflow unless a number justifies more.
- [ ] The needed data, systems and documents are identified.
- **No-go:** the model is being asked to enforce limits or do the maths → move that to code.

## Phase 3 — Harness
- [ ] Every tool has the narrowest workable scope.
- [ ] Retrieval (if any) has its own tool(s); MCP vs. plain tool call decided per tool.
- [ ] Memory added only if an eval justifies it.
- [ ] Observability/tracing is wired in.

## Phase 4 — Evaluation
- [ ] Metrics and targets are defined (incl. kappa, not just accuracy).
- [ ] Scoring runs against the held-out set, which the agent never sees.
- [ ] A cost matrix is applied and the cost of mistakes is reported.
- [ ] Each version is run multiple times (noise) and traced.
- **No-go:** results reported as "correct" without an eval against ground truth.

## Phase 5 — Durable state & HITL
- [ ] State is checkpointed; the run resumes after a crash.
- [ ] Every side effect is idempotent and in its own step.
- [ ] The human-in-the-loop trigger (limit / confidence / irreversibility) is defined.
- [ ] Routine cases are NOT sent to a human (decision fatigue avoided).
- [ ] Who-decided-what-and-when is recorded.

## Phase 6 — Security
- [ ] The lethal trifecta is assessed; at least one leg is broken where all three meet.
- [ ] Tools are least-privilege; no single tool is two legs by itself.
- [ ] Authentication and authorization are both handled (agent scoped to the user).
- [ ] Guardrails are layered (model check → gateway policy → app limit).
- [ ] All tool output and ingested text is treated as untrusted.
- **No-go:** private data + untrusted content + external comms with no mitigation.

## Phase 7 — Deploy & govern
- [ ] The runtime choice is justified against the alternatives.
- [ ] An explicit autonomy map (allow / approve-first / prohibited) exists in config.
- [ ] A human is accountable; audit trail and alerting are in place.
- [ ] A budget with spend alerts is set.

## Phase 8 — Handover & adoption
- [ ] Owner, escalation path and runbook handed over.
- [ ] The agreed evals keep running after handover.
- [ ] Training, sponsorship and a transparency plan are in place.
- [ ] Success criteria were measured on real/held-out work and shared.
