# Process

`uv sync` and `npm install` at the repo root install everything, including a git pre-commit hook. `npm run dev` starts the backend (port 8000), the agent's AgentCore app (127.0.0.1:8080, `uvicorn agent.entrypoint:app` with reload), the Copilot's AgentCore app (127.0.0.1:8081, `uvicorn agent.copilot.entrypoint:app` with reload), the context layer (port 8006, `uv run -m context`) and the dashboard (port 5173), with `.env`. AgentCore's own `agentcore dev` also serves on port 8080, so stop it first. `npm run seed` reseeds the database: Supabase when `DATABASE_URL` is in `.env`, otherwise the SQLite file.

`npm run build` builds the dashboard into `src/undercover/dashboard/dist`, which the backend then serves at `/` (see Deployment in `docs/TECH_STACK.md`).

`npm run check` runs every check:

- Python: ruff (lint and format), pyright, and pytest with 80% coverage, over `src/undercover/` and `context/`
- The server group: `backend.main` imports with only the `server` dependency group, in a temporary environment that leaves `.venv` alone
- The context group: `context.server` imports with only the `context` dependency group, in the same way
- The runtime group: `runtime.main` and `runtime.copilot` import with only the `runtime` dependency group, in the same way, with `src/undercover` on the path as the deployment puts `agent/` beside `runtime/`
- TypeScript: ESLint, Prettier, tsc, and vitest with 80% coverage
- Playwright end-to-end tests, one at a time, since they share one database and the app keeps one piece of the agent's work going at a time

The pre-commit hook runs the format, lint, type and unit test checks on every commit.

## Planning

When asked to plan, as in "Please plan the pilot", write the plan to `docs/PLAN.md` and write no code.

- Plan the code's layout first: the modules each part will have, and what each one holds, following `docs/CODE_STANDARDS.md`.
- For each design choice, check whether the framework already does it. Look it up in the docs (the LangChain docs MCP server for LangChain and LangGraph) and in the installed package. Say in the plan which built-in you'll use, or why you won't. When the framework has a way, a hand-written closure, loop or wrapper needs a reason.
- When you write the agent's instructions, plan a goal and its rules, not a script of steps.
- Split the work into phases, usually 5 or 6, each building on the last. The last phase is always a review of the whole build, before handover (below).
- Give each phase detailed success criteria that you can verify yourself: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server. Include criteria for the structure as well as the behavior, such as a grep showing that backend paths appear only in the API module. Write each one as a checkbox.
- Then stop and wait until you are asked to implement the plan.

## Implementing

When asked to implement the plan, as in "Please implement the plan for the pilot", build every phase in order without stopping. For each phase:

1. Build it, with tests.
2. Review the phase's diff (`git diff`) against `docs/CODE_STANDARDS.md` as a reviewer would, and fix what you find. If the phase made a file hold a second concern, split it now.
3. Check every success criterion and fix whatever fails.
4. Tick off its criteria in the plan and update `docs/STATUS.md`.
5. Commit. The pre-commit hook runs the checks; if it fails, fix the problem and commit again.

## Review before handover

The last phase of every build reviews the whole build's diff (`git diff <first commit of the build>^`) against `docs/CODE_STANDARDS.md`, as the person who reviews the PR will. Look at least for:

- the same thing done in two places or two ways, such as backend calls, URLs or settings
- a module that holds more than one concern, or reaches into another module
- hand-written machinery where the framework has a built-in
- business rules mixed into the harness, or text from another service being matched
- instructions that script steps or copy documents the agent can read
- dead code, and parameters only tests use

Write each finding and its fix into the plan, under "Review before handover", then run `npm run check` and report the results. A green check is necessary, not sufficient: the build is done when the review finds nothing left to fix.

## Rules

- Add tests with each change. Tests never call a model; use a stub model.
- Outside a plan, commit each change once you have checked it.
- Run `npm run check` before you hand work over, and review the diff, as above.
- Never use `git commit --no-verify`.
- Tests never call a model, the judge, Supabase Auth, AWS or the Gateway: they use stub models, a stub judge, test-signed tokens, a stand-in Gateway and a stand-in memory, and the end-to-end tests stand-ins for each.
- Run npm on a Node version the project's `engines` allows (`.npmrc` has `engine-strict`); with nvm, `nvm use 22.23.4` or later.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date.
- Never push.
- Don't open `data/evals/` unless you're asked to.
- For live runs with the real model, reseed once first and keep to the runs the brief or plan names. Check the model provider's limits before a run with many claim agents at once: Groq's free tier allows 8,000 tokens a minute and 200,000 a day, about five claims.
- Everything must work on Windows: write `package.json` scripts as `uv run` commands or `.mjs` files.
