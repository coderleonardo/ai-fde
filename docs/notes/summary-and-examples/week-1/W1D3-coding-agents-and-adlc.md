# W1D3: Coding Agents & the ADLC

> Building software *with* agents like Claude Code while staying accountable, and the
> controls that keep the UnderCover repo honest.

## Learning objectives

By the end of the day you can:

- Use coding agents like Claude Code or OpenCode.
- Build software productively while staying accountable for delivery.
- Explain the ADLC (the Agentic Development Lifecycle).
- Deliver the UnderCover pilot hands-on.

## Key concepts

### Setting the scene

Andrej Karpathy coined "vibe coding" in February 2025. The field then hit an inflection
point in November 2025 with the arrival of Claude Opus 4.5. By the end of the year,
coding agents felt like "some powerful alien tool handed around, except it comes with no
manual."

Claude Code itself began as a side-project by Anthropic engineer Boris Cherny: general
release in April 2025 (the first CLI-based coding assistant), V2 in September 2025 (VS
Code extension, checkpoints, subagents, hooks, skills, background tasks, the SDK).

### The coding-agent landscape

There are three forms: IDE (Cursor, Antigravity, Kiro), plugin (GitHub Copilot) and CLI
(Claude Code, Codex, Gemini CLI, OpenCode). These are "coding agent harnesses": Claude
Code is the harness, Claude Opus is the model. The free route is OpenCode plus OpenCode
Zen.

### Be the boss

We own the code we deliver, and never push slop.

- Give it the brief: spec, style and success criteria, concisely, in markdown.
- Start simple, build in phases with measurable success criteria.
- Challenge it and demand evidence: the test run, the diff, the screenshot.
- You own what ships, and the PR carries your name.

### AGENTS.md

This is markdown the agent reads at the start of every session. We keep it short and
reference detail from it (progressive disclosure). Claude Code, Codex and OpenCode all
read it. A few pro-tips: be clear, be concise, favour positives over negatives, use
`IMPORTANT` sparingly, and above all experiment.

### Permission modes (Claude Code, Shift+Tab)

The modes run Manual, then Accept edits, then Plan, then Auto (the default, where a second
model checks each action), then Bypass (containers/VMs only). We add allow/deny rules in
`.claude/settings.json`.

### Tips for success

Clear context often (`/compact`, `/clear`), plan first, use verifiable phases, commit
often (checkpoints / `/rewind`), ask for two or three options, and keep a progress file.

### MCP: the Model Context Protocol

This is "the USB-C port for AI applications": a standard way to use someone else's tool
and to share yours. We add a server, for example:

```bash
claude mcp add playwright -- npx -y @playwright/mcp@latest
claude mcp list
```

### The two meanings of ADLC

1. Building code with agents, which is today's focus (AWS AI-Driven Development Life
   Cycle, GitHub Spec Kit SDD).
2. Building agents with code, which is most of the rest of the course (LangChain Agent
   Development Lifecycle).

The ADLC rests on three P's: Platform (Harness), Process (Harden) and People (Humans).

## Best-practice examples

### Example 1: A short, reference-style AGENTS.md

This mirrors the real [`AGENTS.md`](../../../../AGENTS.md) at the repo root: short, with the
detail pushed into `docs/` files it links to (progressive disclosure).

```markdown
# UnderCover

## Start here
Read these before you plan or build:
1. docs/SPEC.md       — what the business needs
2. docs/TECH_STACK.md — the tech choices
3. docs/CODE_STANDARDS.md
4. docs/PROCESS.md    — how to plan, build and check

## How we work
- Plan first in docs/PLAN_<NAME>.md, then implement after review.
- Every change must pass `npm run check` before commit.

IMPORTANT: build only what docs/ asks for; don't build ahead.
```

We do this because the agent gets the rules in a few hundred tokens and follows links
only when it needs the detail, which is cheaper per turn and easier to keep current.

### Example 2: The repo's controls as a quality gate

The UnderCover repo makes every change pass checks, wired through
[`lefthook.yml`](../../../../lefthook.yml) and configured in
[`pyproject.toml`](../../../../pyproject.toml). This is how we harden the process so the
agent cannot quietly bypass it.

```bash
uv sync         # Python packages (Day 1)
npm install     # Node packages + the lefthook pre-commit hook + Playwright
npm run dev     # backend + dashboard on localhost:5173
npm run check   # ruff + pyright + pytest, then tsc/eslint, then Playwright
git commit      # the pre-commit hook formats and checks first
```

The actual `pyproject.toml` enforces ruff lint rules (including `S` for
security/bandit), mccabe complexity at most 10, and `pytest --cov` with
`fail_under = 80`. We let the hook be the source of truth so "tests pass" means the same
thing for us and the agent.

### Example 3: A phase plan with success criteria

We ask for a plan before any code, with criteria the agent checks before moving on:

```markdown
## Phase 2 — Claims queue API
Build: GET /api/claims returns the queue with each claim's status.
Success criteria:
- [ ] pytest covers waiting / in-progress / decided states
- [ ] `npm run check` passes
- [ ] response matches the OpenAPI schema
```

We do this because verifiable phases keep the agent honest and make review fast.

## UnderCover connection

- Today Claude Code builds the pilot from [`docs/SPEC.md`](../../../../docs/SPEC.md):
  "Please plan the pilot" → `docs/PLAN.md` → "Please implement the plan for the pilot".
- The three pieces, in `src/undercover/`: `backend/` (FastAPI + SQLite), `agent/`
  (LangChain), `dashboard/` (React/Vite/TS); the dashboard and agent talk only to the
  backend's API.
- On the free route, free models need more guidance than Claude Code: take very small
  incremental steps, run `npm run check` after each, commit at every point, and expect a
  second or third try. (Or just `git checkout week1day3-end` for the reference build.)
- Share your work: write up your pilot as a pull request, adding a
  `community_contributions/your-name/` folder with a `PILOT.md` (what you did, takeaways, a
  link to your repo), optionally your `docs/PLAN.md`, and open a PR from your fork.
- Reference build: `git checkout week1day3-end`.

## Pitfalls & best practices

- Keep `AGENTS.md` short and link out; do not dump everything into it.
- Demand evidence (diffs, test output); do not get lazy and trust "it works".
- Commit often so you can `/rewind` or `git` back.
- Remember that accountability, evaluations, judgement, taste and the harness stay with
  the human.

## References

- Deck: `FDE W1D3.pptx` (extract: [`../_extracted/FDE_W1D3.txt`](../../_extracted/FDE_W1D3.txt)).
- Repo: [`AGENTS.md`](../../../../AGENTS.md), [`docs/PROCESS.md`](../../../../docs/PROCESS.md),
  [`docs/CODE_STANDARDS.md`](../../../../docs/CODE_STANDARDS.md),
  [`pyproject.toml`](../../../../pyproject.toml), [`lefthook.yml`](../../../../lefthook.yml).
