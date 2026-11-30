# Plan: <project name>

> Fill every section with the project's real answers from discovery. Replace the
> `<...>` placeholders. Keep it reviewable: a human approves this before any build.
> Save as `docs/PLAN_<NAME>.md` (or the project's convention).

## 1. Problem and baseline (Phase 0–1)

- Business problem (as a number): <what we move, and by how much>
- Cost today: <time / money / errors>
- Non-agent baseline: <the simplest alternative, and why it's not enough>
- Ambition level: <automation | acceleration | differentiation>
- Sponsor: <name/role>  ·  Owner (after handover): <name/role>

## 2. Success criteria and evals (Phase 1, 4)

- Success criteria (business terms): <e.g. ≥ X% straight-through at ≥ baseline accuracy>
- Metrics: <accuracy, Cohen's kappa, precision/recall, straight-through, cost of mistakes>
- Baseline value: <current number>  ·  Target: <goal>
- Ground truth / held-out set: <source; how it's kept out of the agent's sight>
- Cost matrix: <cost of each mistake type>
- Repeats per run: <N, for noise>

## 3. Design (Phase 2–3)

- Model's judgment vs. code's rules: <what the model decides | what tools enforce>
- Agents/workflow: <one agent + workflow; justify any extra agent with a number>
- Harness: <tools (+ scope), retrieval, MCP vs. tool call, memory if justified, observability>
- Data/systems/integrations: <what it reaches>
- Architecture diagram: <a Mermaid diagram of the components, data flows and trust
  boundaries, with the lethal trifecta's legs labelled; omit for a single LLM call or a
  short script>

## 4. Durability & human-in-the-loop (Phase 5)

- Durable state: <checkpointing; resume-after-crash approach>
- Side effects: <which; how made idempotent; isolated in their own step>
- Human-in-the-loop trigger: <limit / confidence / irreversibility>
- What the human sees and can do: <approve / reject / change; what's recorded>

## 5. Security review, the committee's three questions (Phase 6)

- Data: <exactly what leaves our systems; minimisation; encryption; vendor + SOC 2 + no-training>
- Autonomy: <what runs unattended; threshold; monitoring>
- Accountability: <owner of errors; plan when they recur>
- Lethal trifecta: <private data? untrusted content? external comms? which leg we remove>
- Guardrails: <model check, then gateway policy, then app limit>
- Auth/authorization: <how users sign in; how the agent is scoped to their permissions>

## 6. Deployment & governance (Phase 7)

- Runtime: <own infra | managed runtime | model-lab harness, and why>
- Autonomy map:

  | Action | allow | approve-first | prohibited |
  |---|---|---|---|
  | <action> | | | |

- Budget & alerts: <monthly budget; alert thresholds; where alerts go>
- Accountable human: <name/role>  ·  Regulation/policy: <e.g. EU AI Act>

## 7. Phased build (with per-phase success criteria)

List the build in phases (usually 5–6) a human can review and verify. Each phase states
what it builds, then checkbox criteria you can verify yourself: tests that pass, commands
and their output, pages checked. The last phase is always a review of the whole build.

### Phase A: <name>
Builds: <...>
- [ ] <verifiable criterion, e.g. `pytest tests/test_ingest.py` passes>
- [ ] <verifiable criterion>

### Phase B: <name>
Builds: <...>
- [ ] <verifiable criterion>

### Phase C: <name>
Builds: <...>
- [ ] <verifiable criterion>

### Final phase: Review before handover
- [ ] The whole diff reviewed against `CODE_STANDARDS.md`; findings fixed
- [ ] Evals run on the held-out set; results vs. target recorded
- [ ] The go/no-go checklist passes for every phase
- [ ] `STATUS.md` is current

## 8. Handover & adoption (Phase 8)

- Owner & escalation: <...>  ·  Runbook: <where it lives>
- Ongoing evals: <how they keep running>
- Adoption: <training; sponsorship; transparency plan>

---

### Open questions / assumptions

- <anything still unknown, ask the human rather than assuming>
