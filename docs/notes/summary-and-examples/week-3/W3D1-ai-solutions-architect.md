# W3D1 — AI Solutions Architect

> The lifecycle of delivering an AI project as an FDE: discovery, architecture decisions,
> governance, responsible AI, and handover.

## Learning objectives

By the end of the day you can:

- Detail the lifecycle for developing and deploying agents as an FDE.
- Outline the major systems-architecture decisions.
- Understand governance models and responsible-AI concerns.
- Explain the importance of handover, adoption and feedback.

## Key concepts

### Two meanings of ADLC

Easily confused, so pin them down:

1. **Building agents *with* code** — today's topic: the emerging process for building AI
   agents (risks and controls, evaluations, adoption, observability, maintenance).
   Named by LangChain ("Agent Development Lifecycle") and Microsoft Foundry.
2. **Building code *with* agents** — Week 1 Day 3: writing software with agents like
   Claude Code while staying accountable. Named by AWS ("AI-Driven Development Life Cycle")
   and GitHub Spec Kit SDD.

### The agent development lifecycle

Five phases, with ownership, governance, evals and change management throughout:

1. **Discovery** — sponsors and an owner, business case, evals/baseline/success criteria,
   adoption plan.
2. **R&D** — data curation, experiments with evals, how much autonomy, frameworks and
   architecture.
3. **Development** — agent + harness engineering, integration and tests, observability.
4. **Implementation** — pilot and user acceptance, staged rollout, training, handover.
5. **Maintenance** — monitoring, improvement, human feedback, drift/bias tests; upgrade,
   merge or retire.

### Discovery and ideation

Prioritise use cases that solve a **measurable** business problem. Key points:

- **The bar has risen** — three levels of ambition, each worth more than the last:
  - **Automation** — do things *cheaper* (e.g. "file my expenses").
  - **Acceleration** — do things *faster* (e.g. "get new clients").
  - **Differentiation** — do *different* things (e.g. "find a new product strategy").
- **Three questions to screen each use case:**
  1. Does it **avoid the Week 2 traps** (an "Agent for X", human-like agents, plausible vs accurate)?
  2. Does it use your **own data, connections and evals** — the things a competitor can't copy?
  3. Is it **automation, acceleration or differentiation**?
- **Rank the survivors with RICE** (reach, impact, confidence, effort) to choose what to build first.

### Systems architecture

The systems *around* the agent: LLM/MCP gateways (W3D2), common integrations and the
context/data layer (W3D3). **Start as simple as possible** — no major internal build, no
heavyweight product, keep prompts with the apps, and expect a redesign within a year.

### Where the agent runs

| Option | Examples | What you get |
|---|---|---|
| Your own infrastructure | AWS Lambda, ECS, Cloud Run, Kubernetes, Render | any framework/model; state & scaling are yours |
| A managed runtime | AgentCore Runtime, Google Agent Runtime, Foundry | any framework/model; memory & identity built in |
| The model lab runs it | Claude Managed Agents, OpenAI Agents API | the lab's harness, only the lab's models |

### Governance and autonomy

Three levels (firmwide leadership, project committee, working group) with a **sponsor's
tollgate after each phase**. Autonomy is a **risk-based** decision — for UnderCover:

- **Automatic:** read the claim, search the wording, calculate the payout, decide, pay up
  to $1,000.
- **Approval first:** pay over $1,000, edit the prompt/rules, change the model/recipe.
- **Prohibited:** sign off its own payout, change the $1,000 limit, see held-out answers,
  edit the eval sets.

Assess each action for risk appetite, consequence, verifiability, reversibility, and
security/privacy/IP.

### Managing many agents

As organisations run more agents, some products treat them **like staff** — a roster with
identities:

| Product | What it does |
|---|---|
| **Microsoft Agent 365** + **Entra Agent ID** | gives each agent an identity in the directory |
| **Workday Agent System of Record** | an HR-style roster of agents |
| **AWS Agent Registry** | a catalogue of the agents an org runs |
| **OpenAI Frontier** | positions agents as "AI coworkers" |

The course's recommendation is the **opposite framing**: treat an agent like any other
**software asset** that solves a commercial problem, not like an employee. UnderCover's
agents (dispatcher, claim agents, improver) are features of one product with an
accountable owner, versioned config and permissions, and recorded traces and spend.

### Responsible AI

Six pillars: **safety, fairness/bias, security, privacy, transparency, accountability** —
each needs an owner, and you budget for them during and after the project.

- **Privacy:** everything in the context is sent to the provider; review an LLM provider
  like any vendor (a SOC2 provider is the same as any SOC2 vendor) and send only the
  personal data the task needs.
- **Accountability:** a human is always accountable; the LLM is the tool, not the owner.
  In practice: a human in the loop where appropriate, approval steps for consequential
  actions, an audit trail with alerting, clear ownership — and **regulation is arriving,
  such as the EU AI Act**.

### Handover and adoption

The goal of handover is simple: **the client's team can run the agent without the FDE**.
Two sides to get there:

- **Handover** — hand over the thing and the responsibility for it:
  - **Ownership and escalation** — a named service owner, and who to call when it breaks.
  - **Knowledge transfer** — how it works, how to change it, the runbook for operating it.
  - **Ongoing measurement** — the evals and success criteria keep running after you leave,
    so drift or regressions show up.
- **Adoption** — get people to actually use and trust it:
  - **Training and support** — the handlers know how to work with it day to day.
  - **Sponsors and top-down change** — leadership backs the change, not just the FDE.
  - **Demonstrate output accuracy** — show it meets the agreed success criteria on real
    work, so trust is earned, not assumed.
  - **Transparency on usage** — people can see what the agent did and why.

Handover without adoption leaves a system no one uses; adoption without handover leaves a
team that can't run it. You need both.

## The committee's three questions (a reusable checklist)

From the Day 1 role-play with UnderCover's Head of Risk and Compliance: before a risk
committee backs any AI project, expect to settle **three questions**, and expect
follow-ups that push past the first answer to specifics. Use this on **every** AI project.

### 1. Data — where does the customer's data go, and how much does the model see?

- **Minimise what's sent.** Send only the data the task needs; for UnderCover that's the
  **claim text, no personal/PII**.
- **Protect it in transit and at rest** — encryption and the usual safeguards.
- **Vet the vendor formally, not just by reading docs** — check certifications
  (**SOC 2**), independent security audits, and the setting that your data is **not used
  to train** the provider's models.
- Be ready to name exactly *which fields* leave your systems and *to whom*.

### 2. Autonomy — what can the agent do without a person checking it?

- **State the actions** it can take unattended (approve / decline / refer).
- **Define the threshold** for auto vs. human review, and why — UnderCover pays
  automatically up to **$1,000** and routes anything above to a handler's sign-off.
- **Monitor it** — trace every run (Langfuse) so you can show the system is behaving as
  intended.

### 3. Accountability — who is responsible when it gets one wrong?

- **Name an accountable owner.** The **service owner** detects and reports errors; the
  **FDE** makes the corrections. A human is always accountable — never the model.
- **Have a contingency plan for frequent or serious errors**, not just one-offs:
  **save every step**, find the **most common failures**, and **improve the agent** so
  they don't recur (the W2D5 improvement loop).

> Lesson from the role-play: vague answers ("the data we need", "we read the docs") don't
> pass — the committee keeps asking until you give the **specific** safeguard, threshold
> or owner. Prepare concrete answers to all three before the review.

## Best-practice example

### Example — Encode the autonomy policy as an explicit allow/approve/deny map

The deck's autonomy decision maps directly onto UnderCover's real rule in
[`data/company.json`](../../../../data/company.json) (`payout_approval_limit: 1000`). Making
it an explicit table in code/config — not a vibe in the prompt — is the best practice.

```python
AUTONOMY = {
    "read_claim":        "auto",
    "search_wording":    "auto",
    "calculate_payout":  "auto",
    "decide":            "auto",
    "pay":               "auto_if_<=1000_else_approval",   # the $1,000 tollgate
    "edit_prompt_rules": "approval",
    "change_model":      "approval",
    "sign_off_own_payout": "prohibited",
    "change_limit":      "prohibited",
    "see_held_out":      "prohibited",
}
```

Why: an explicit map is auditable, reviewable at a governance tollgate, and enforced the
same way everywhere — rather than relying on the model to "remember" what it may do. It
becomes the Cedar policy and app limit you build on [W3D2](W3D2-security-guardrails-api-gateways.md).

## AWS setup (Day 1 lab)

Week 3 runs UnderCover on AWS. The Day 1 lab
([`labs/week3day1.ipynb`](../../../../labs/week3day1.ipynb)) sets up the account once,
in order:

1. **Open an AWS account** — the Paid plan, with a card. New customers get up to **$200**
   in credits.
2. **Turn on MFA for the root user** — a passkey or an authenticator app. Then stop using
   root for daily work.
3. **Choose `us-east-1`** — set the console's region selector and leave it there;
   everything for Week 3 is built in **one region**.
4. **Billing access and a budget** — a **$10/month** budget with alerts at **50%, 80% and
   100%** (credits excluded). AWS has no hard spending cap, so the budget + alerts are your
   safety net.
5. **Create the IAM user** — the `undercover-course` **policy** and **group**, then an
   **access key** for that user (you work as this user, not root).
6. **Install the AWS CLI v2** and verify:
   ```bash
   aws configure                 # paste the access key / secret / region (us-east-1)
   aws sts get-caller-identity   # confirms who you are
   ```

Notes:
- **Nothing on AgentCore today** — the Gateway and the Policy come on **Day 2**.
- **The free route** uses a **Render** account instead
  ([`labs/week3day1free.ipynb`](../../../../labs/week3day1free.ipynb)).
- Watch spend any time with `uv run monitor.py`, and run each lab's teardown at the end.

## UnderCover connection

- Lab [`labs/week3day1.ipynb`](../../../../labs/week3day1.ipynb) sets up AWS — see the
  **AWS setup** section above for the steps. The free route uses Render
  ([`labs/week3day1free.ipynb`](../../../../labs/week3day1free.ipynb)).
- UnderCover's agents (dispatcher, claim agents, improver) are treated as features of one
  product with an accountable owner, versions/permissions and recorded traces/spend.

## Pitfalls & best practices

- **Do** define evals and success criteria in discovery and measure them at handover.
- **Do** keep architecture light; expect to redesign within a year.
- **Do** set autonomy per action by risk; build in review screens and audit trails.
- **Do** set a cloud budget with alerts — AWS has no hard spending cap.
- **Remember** you (the human) are accountable; you can't blame the LLM.

## References

- Deck: `FDE W3D1.pptx` (extract: [`../_extracted/FDE_W3D1.txt`](../../_extracted/FDE_W3D1.txt)).
- Repo: [`labs/week3day1.ipynb`](../../../../labs/week3day1.ipynb),
  [`data/company.json`](../../../../data/company.json), [`monitor.py`](../../../../monitor.py).
