# agentic-project-lifecycle, an Agent Skill

A reusable [Agent Skill](https://agentskills.io) that guides a coding agent through
planning, building or refactoring a generative-AI / agentic-AI project, from "should
this even be an agent?" to handover. It makes the agent run discovery, ask the right
questions, apply the right guardrails, and produce a plan you approve before any code is
written. For an existing project, it assesses the code and measures today's behaviour first.

> Credit: the framework and its worked example are distilled from Ed Donner's course
> *"AI FDE: The Forward Deployed Engineer & Agentic AI Architect"*
> ([edwarddonner.com](https://edwarddonner.com/)). This skill packages those ideas for
> reuse.

## What it does

When you start (or review) an AI-agent / LLM / RAG project, the skill has the agent:

- Decide whether an agent is the right tool: reject "an Agent for X" with no
  measurable problem; try a non-agent baseline first.
- Run discovery by asking a focused question bank (including the committee's three
  questions: data, autonomy, accountability) instead of assuming.
- Walk 8 phases (discovery, design, harness, evals, durable state and human-in-the-loop,
  security, deploy, handover), each with a go/no-go gate.
- Set up the `docs/` scaffolding with clear ownership: which documents a human seeds
  (spec, brand, briefs) vs. which the agent drafts, and the approval gates between them.
- Write a reviewable plan from a template, and stop for your approval before
  building.
- Draw an architecture diagram in the plan when the design has several components or
  crosses a trust boundary, marking where private data is read, where untrusted content
  enters and where data leaves. On an existing project it also draws the current system.
- Use idiomatic code patterns per phase (the agent loop, tools, structured output,
  agentic RAG, the eval harness with a cost matrix and Cohen's kappa, a durable LangGraph
  graph with human-in-the-loop, guardrails, the autonomy map, a Mermaid diagram template).

## Install

A skill is just a folder with a `SKILL.md`. Drop this folder into the skills directory your
agent scans:

- VS Code (GitHub Copilot) and the open Agent Skills convention: `.agents/skills/`
- Claude Code: `.claude/skills/` (or your configured skills path)
- Other agents: wherever that client discovers skills

```bash
# example: into a project's .agents/skills/
cp -r agentic-project-lifecycle /path/to/your/project/.agents/skills/
```

Keep the folder name `agentic-project-lifecycle` (it must match the `name` in `SKILL.md`).

## Use

Just start an AI project in your agent chat. The skill activates on prompts like:

- "Help me plan a new AI agent for …"
- "I want to build a RAG system that …"
- "Scope / architect this LLM feature."
- "Refactor / harden our existing agent."

The agent loads the skill, runs discovery, and produces a plan for you to approve. You stay
in control: it asks before assuming, and it won't build until you approve the plan. On an
existing project it first assesses the code and lists findings against each phase,
measures today's behaviour as the baseline, and changes nothing until the plan is
approved.

## What's inside

| File | For | Purpose |
|---|---|---|
| `SKILL.md` | the agent | The method: when to activate, the phase checklist, the gates |
| `references/phases.md` | the agent | Each phase in depth, with a worked example |
| `references/discovery-questions.md` | the agent | The question bank |
| `references/checklists.md` | the agent | Go/no-go gate per phase |
| `references/project-docs.md` | the agent | How to set up `docs/` (human-seeded vs. agent-drafted) |
| `references/existing-project.md` | the agent | Assess, baseline, pin with tests and plan a refactor of an existing project |
| `references/code-patterns.md` | the agent | Idiomatic code per phase |
| `assets/PLAN_TEMPLATE.md` | the agent | The plan it fills in for your review |
| `evals/evals.json` | maintainers | Test prompts, expected outputs and assertions |
| `README.md` | you | This file |
| `LICENSE` | Licence | MIT |

The `references/` and `assets/` files are loaded by the agent on demand
(progressive disclosure), so `SKILL.md` stays small.

## Testing the skill

`evals/evals.json` holds four test prompts: a support-email agent, an invoice task that
shouldn't be an agent, a RAG project with empty `docs/`, and a refactor of an existing
refund agent (the sample project is in `evals/files/refund-agent/`). Following the
[Agent Skills evaluation guide](https://agentskills.io/skill-creation/evaluating-skills),
run each prompt in a fresh session with and without the skill, then check the output
against its assertions. Re-run them after any change to `SKILL.md`.

## Stack assumptions

The code patterns use an OpenAI-compatible model via `ChatOpenAI` (OpenRouter, Groq, etc.),
LangChain `create_agent` / LangGraph, and Langfuse for evals. The *shape* of each pattern
is reusable; adapt the libraries and the example domain (a claims agent) to your own.

## License

MIT, see [LICENSE](LICENSE).
