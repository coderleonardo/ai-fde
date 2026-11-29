# Week 3 Summary Sheet — Become an AI FDE

> One-page recap of Week 3, from the official handout, with pointers to the day notes.

## Delivering an AI project ([W3D1](W3D1-ai-solutions-architect.md))

- **Lifecycle:** discovery, R&D, development, implementation, maintenance.
- The FDE bridges the business and technical teams in every phase.
- **Discovery:** use cases, a baseline and success criteria. Rank with **RICE**.
- The bar has risen: **automation → acceleration → differentiation**.
- R&D: have a plan B and a plan C ready.
- **Governance:** a leadership group, a project committee, a working group, and a
  sponsor's **tollgate** after each phase.
- **Success criteria:** agree them at the start and measure them at handover.
- **Handover:** the client runs it without you — knowledge transfer, measurement,
  ownership, escalation.
- **Adoption:** training, sponsors, proof of accuracy, openness about usage.
- **Feedback to your employer:** product gaps and reusable work.

## Autonomy and responsible AI ([W3D1](W3D1-ai-solutions-architect.md))

- **Per action:** automatic, approval above a threshold, or prohibited.
- Weigh risk appetite, consequences, verifiability, reversibility, security, privacy, IP.
- Build it in: review screens, audit trails, planned delays.
- Many agents: an **inventory** like any other software, not a staff list.
- **Six pillars:** safety, fairness/bias, security, privacy, transparency, accountability
  — each needs an owner.
- **Privacy:** review an LLM provider like any vendor; send only the personal data the
  task needs.
- **Accountability:** always a human — you can't blame the LLM.

## Security and gateways ([W3D2](W3D2-security-guardrails-api-gateways.md))

- Three risks: where it runs (sandboxes), its APIs (scope), prompt injection.
- **Lethal trifecta** (Simon Willison): private data, untrusted content, external
  communication. A wide-scope API (e.g. moving money) can stand in for private data and
  external comms.
- **Guardrails:** LLM validators, coded checks for PII/keys, user flagging, tests on
  golden data. Keyword checks fall to rewording; model checks do better — count their
  false alarms.
- **Layers:** a model check, a gateway policy, app limits. None is bulletproof.
- **Authentication** = who is calling; **authorization** = what it may do.
- **Gateways:** API (keys, logs, rate limits), MCP (tools and who may use them), model
  (routing, budgets, fallbacks). A gateway call: check identity → check policy → add the
  target's credentials.
- **Policies:** log-only first, then enforce. Keep gateways light and easy to migrate off.

## Context and integrations ([W3D3](W3D3-context-layer-and-integrations.md))

- **Context layer:** what the data means, how work is done, what an agent may see and do,
  where data came from.
- Mostly established practice: data dictionaries, glossaries, manuals, access controls,
  lineage.
- **Provenance:** source system, owner, review date. Data quality is the hard part —
  budget for it.
- **Four places:** the gateway (security's rules), the context layer (business data),
  memory (the agent's notes), the database (system of record).
- Ask: one authoritative source? read or write? data boundaries? permissions?
- One MCP gateway for company APIs, the context layer and tools like Jira.
- **Memory:** short-term in the conversation, long-term in namespaces (e.g. per customer).
  Start with one kind; add more when tests show it helps. Keep it light — heavyweight
  layers may date in a year; prompts stay in the apps.

## Production deployment ([W3D4](W3D4-production-deployment.md))

- **Where it runs:** your own infrastructure, a managed runtime, or the model lab.
- For production: settings, a secrets vault, who may call it, limits, logs, cost.
- **Long-running work:** reply at once, keep working, let the app poll.
- **Durable execution:** checkpoints outside the process, so a new session can resume by
  thread ID.
- At a client: ask their IT team for an IAM user with the permissions you need.
- **Cloud hygiene:** MFA on root, a narrow IAM user, budget alerts (AWS has no hard cap),
  teardowns.

## AWS Bedrock AgentCore ([W3D2](W3D2-security-guardrails-api-gateways.md)–[W3D5](W3D5-capstone.md))

- **Gateway:** APIs, Lambda functions and MCP servers as one set of MCP tools.
- **Policy:** Cedar rules on each tool call.
- **Identity:** the agent's keys and secrets.
- **Memory:** semantic, preference, summary and episodic strategies.
- **Runtime:** any framework, a microVM per session; idle sessions end; background work up
  to ~8 hours.
- **CLI:** `agentcore create`, `dev`, `deploy`, `invoke`, `remove all`.

## References

- Handout: `Week 3 Handout.pdf` (extract: [`../_extracted/Week_3_Handout.txt`](../../_extracted/Week_3_Handout.txt)).
- Day notes: [W3D1](W3D1-ai-solutions-architect.md) ·
  [W3D2](W3D2-security-guardrails-api-gateways.md) ·
  [W3D3](W3D3-context-layer-and-integrations.md) ·
  [W3D4](W3D4-production-deployment.md) · [W3D5](W3D5-capstone.md).
