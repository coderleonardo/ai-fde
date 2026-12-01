# Status

The claims pilot is built, from `docs/PLAN.md`, and so is the agent's harness, from `docs/PLAN_HARNESS.md`, with the fixes from its review (`docs/PLAN_HUMAN_REVIEW_HARNESS.md`). Durable state is built, from `docs/PLAN_DURABLE.md` (three of its live checks are still open). The swarm and the scoreboard are built, from `docs/PLAN_SWARM.md` (its live runs wait on Groq's free tier). The improver and sign-in are built, from `docs/PLAN_IMPROVE.md` (Phases 1 to 7, the documents and the review before handover; its live runs wait on the setup listed there). The security changes before AWS are built, from `docs/PLAN_SECURE.md`: the agent's API key, the check for instructions hidden in a claim (with CLM-1901 in the queue), the agent's own API with a sign-off that pays, and the app ready for AWS Lambda (its live checks pass on the free route, `MODEL_NAME`, apart from a dispatch of the whole queue, which needs a paid Groq tier; see "Live checks" there). The context layer, the agent's memory and the Gateway are built, from `docs/PLAN_CONTEXT.md` (its live checks ran on the direct route with memory off and `MODEL_NAME` on Groq; a dispatch of the whole queue needs a paid Groq tier). Reseed after this build: the schema changed. The claim page shows each step of the agent's work by kind (tool calls under the Gateway's names on that route, lookups with where they came from, memory searches and saves, refusals labeled by whose they were), a Context used panel grouped by file, and the whole decision record with its calculation. With `UNDERCOVER_MEMORY_ID` set, the claim agent saves each claim it decides and its decision to AgentCore Memory, and searches that customer's memories with `search_memory`; evaluations work without memory. Every decision record is complete under claims manual section 14: the calculation for an approval (from `calculate_payout` on the same attempt), who made it, when, and the manual's version. The context layer serves `context/` over MCP (`uv run -m context`, port 8006, started by `npm run dev`), the app no longer serves the documents' sections, and seeding reads the plans and the manual's version from `context/`. The claim agent's tools and its payment go through a route, the AgentCore Gateway when `UNDERCOVER_GATEWAY_URL` is set or the app directly, and a payment the Gateway refuses waits for a handler's sign-off.

Sending claims back and the agent on AgentCore Runtime are built, from `docs/PLAN_RUNTIME.md`. Reseed after this build: the schema changed. A senior handler can sign off a held approval or send it back with a note; the agent decides a sent-back claim again with the note, on its paused thread, and the claim page shows each decision that was sent back. The agent is an AgentCore app (`agent/entrypoint.py`), served by `npm run dev` on 127.0.0.1:8080 and started on Runtime by the platform team's `runtime/main.py`; the app reaches it there, or on AgentCore Runtime with `UNDERCOVER_AGENT_RUNTIME`. The app now creates every dispatch, evaluation and round and records each review, keeps one piece of the agent's work going at a time, and counts work the agent hasn't spoken of for five minutes as stopped.

The product's code is in `src/undercover/` (from `docs/PLAN_SRC_LAYOUT.md`); the import names stay `backend` and `agent`, as the project installs with that folder on the path.

- `src/undercover/backend/`: FastAPI on SQLAlchemy Core, in routers:
  - `paths.py` finds `data/` (the repo's root, or beside the backend in the deployment package), the local database and the dashboard's build
  - `main.py` builds the app and creates and seeds the tables at startup if they don't exist; `handler` is the app on Lambda (Mangum, the startup hook off)
  - `dashboard.py` serves the dashboard's build from `src/undercover/dashboard/dist` at `/`, when there is one
  - `agent_api.py` `GET /api/agent/openapi.json`, the claim agent's eight operations for the AgentCore Gateway
  - `db.py` the engine: Supabase when `DATABASE_URL` is set (tables in the `undercover` schema, at most 4 connections, which requests wait for), otherwise the SQLite file at `UNDERCOVER_DB` (default `src/undercover/backend/undercover.db`). On Lambda (`AWS_LAMBDA_FUNCTION_NAME` set), a connection for each request, no prepared statements and the schema in each statement
  - `tables.py` the tables; `seed.py` loads them from `data/`: the records, the settings and the models allowed, version 1 of the configuration and of the recipe, and from `data/security/` CLM-1901 with its policy and customer (not its decision), and from `data/evals/` the held-out claims and both sets' handler decisions with their reasons, in tables of their own (`npm run seed` reseeds)
  - `auth.py` the sign-in check (Supabase Auth's tokens against the project's public keys) and `GET /api/me`; the agent's key (`X-API-Key`, `UNDERCOVER_API_KEY`). Every route but `/api/health` has a guard: `AGENT`, `AGENT_OR_HANDLER`, or `SignedIn`/`Senior`/`SIGNED_IN`
  - `settings.py` the platform's settings and the models allowed, with who changed what; `approval_limit` and `price` read from them
  - `versions.py` reads the versions of the configuration and the recipe and which is current; `configuration.py` serves them, with their diffs; the claim agent's view of a version holds no scores
  - `records.py` serves policies, customers and the documents' sections
  - `decision_record.py`: claims manual section 14's checks on a decision record, and the calculation an approval rests on
  - `payout_rules.py` and `payouts.py`: UnderCover's payout rules behind `calculate_payout`, with the approval limit from the settings
  - `claims.py` a claim's lifecycle; the queue leaves out evaluation copies, and a copy can't be signed off or run on its own. A sign-off records the signed-in handler and pays the claim, only while the claim waits for it; a payment over the approval limit is refused with a 403
  - `send_backs.py` sending a held approval back with a note, keeping the decision sent back, and the agent taking a sent-back claim, first caller only
  - `runs.py` dispatches and evaluations as runs, which the app creates and hands to the agent, each recording its version and any round; a claim isn't started for a round that's stopped or has spent its limit, and an evaluation that leaves copies unworked finishes as stopped
  - `work.py` one piece of the agent's work at a time, under a one-row lock; work quiet for five minutes is stopped with its reason; the agent's heartbeats
  - `evaluations.py` an evaluation's copies and the scoreboard; `scoring.py` the labs' measures; `grading.py` and `judge.py` the judge, Jev on OpenRouter's Decisions endpoint, grading each evaluation as it finishes
  - `rounds.py` the improver's rounds, with `rule.py` (keep or roll back), `version_scores.py`, `spending.py` and `improver_view.py`
  - `usage.py` each model call's tokens, priced, and each spell of the agent's work, with the run they happened in
  - `agent_service.py` every operation the app asks of the agent; `agent_runtime.py` sends it, to `/invocations` at `UNDERCOVER_AGENT` (default `http://127.0.0.1:8080`) with the agent's key, or to AgentCore Runtime when `UNDERCOVER_AGENT_RUNTIME` is set

  The handler decisions and the held-out claims are read only by `seed.py`, `evaluations.py`, `grading.py` and `improver_view.py`.
- `src/undercover/agent/`: the UnderCover Agent on Groq. Each claim agent is built from its run's version of the configuration (version 1 is `qwen/qwen3.8-27b` at the default effort), or with `MODEL_NAME` set, that model:
  - `api.py`: every call the claim agent and its operations make to the backend, at `UNDERCOVER_API` (default `http://127.0.0.1:8000`), with no way to the scores, rounds or handlers' decisions. A refusal raises `Refused`; a refused connection is retried for about 30 seconds.
  - `improver.py`: the improver, a `create_agent` on Groq's `openai/gpt-oss-120b` at medium effort with the lab's four tools, `HumanInTheLoopMiddleware` on its proposals, a cap on its calls and a `PostgresSaver` of its own; `improver_api.py` its own backend client.
  - `dispatcher.py`: the dispatcher, a LangGraph graph with no model, which works a dispatch's or evaluation's claims N at a time.
  - `screening.py`: the check for instructions hidden in a claim, from the security lab, the graph's first node; a flagged claim is referred before the model sees it.
  - `harness.py`: the model for a version, the check's model (GPT-6 Luna on OpenRouter, or `MODEL_NAME`), `work_in_run` (the dispatcher's one way into the claim agent), `run_claim`, and `take_paused` with `resume` for a claim paused for a handler's answer.
  - `tools.py`, `graph.py`, `checkpoints.py`, `claims.py`: the claim agent's tools (thin layers over a route, filling in the claim's ids), its graph (which records each call's tokens, and remembers each decision), its saved progress and UnderCover's rules around a claim.
  - `routes.py`, `gateway.py`, `direct.py`, `mcp_calls.py`: the route the model's tools and the payment take, the AgentCore Gateway (SigV4) or the app and the context layer directly, and calling one MCP tool from synchronous code.
  - `memory.py`: AgentCore Memory, the two events saved after a decision and the search kept to one customer. `steps.py`: each tool call and its outcome as typed steps. `refusals.py` and `catalog.py`: the refusals the model sees, and which system answers each tool.
  - `tracing.py`: Langfuse, one session per claim and thread, tagged with its run and round, and one session for each round's improver work.
  - `entrypoint.py`: the AgentCore app, one entrypoint for every operation; `operations.py`: the payloads (`work_run`, `work_round`, `carry_round_on`, `run_claim`, `resume_claim`, `health`) and the work each starts; `readiness.py`: getting ready on the first request (credentials from AgentCore Identity on Runtime, the key, the pool); `heartbeat.py`: telling the app every minute that the work goes on. `__main__.py`: `uv run -m agent CLM-1001` works one claim.
  - The instructions, `src/undercover/backend/instructions/claim.md` (version 1 of the configuration), `improver.md` and `recipe.md`. The agent needs `GROQ_API_KEY`, and the judge `OPENROUTER_API_KEY`, in `.env`.
- `context/`: the context layer, an MCP server over data governance's seven files (`files.py` reads them once; `server.py` serves the seven read-only tools and is the Lambda handler; `uv run -m context`).
- `src/undercover/dashboard/`: React. Handlers sign in through Supabase Auth (`auth.ts`). Seven views, each with the same page header: the queue with its latest dispatch, each claim in full (a sign-off as the signed-in handler, or why they can't), the scoreboard with each evaluation's claims and grades, the improvement page, the configuration, and the settings with the appearance. Brand fonts and colors; light, dark or the computer's, remembered by the browser.
- `src/undercover/e2e/`: Playwright tests on their own backend (port 8001, a fresh SQLite file), dashboard (port 5174) and stand-ins for the agent's AgentCore app (8003), Supabase Auth (8004) and the judge (8005), one test at a time. They sign in through the stand-in and never call a model, the judge or Supabase.

Not built, as the spec says: sign-up, real payments and messages to customers.

## Running it

- Put `DATABASE_URL` (Supabase's session pooler connection string), `GROQ_API_KEY`, `OPENROUTER_API_KEY` (the judge and the check), `UNDERCOVER_API_KEY` (from `secrets.token_urlsafe(32)`) and the Langfuse keys in `.env`. For sign-in, follow the lab's "Setting up for the product" (`labs/week2day5.ipynb`): add the handlers as users in Supabase Auth, turn sign-ups off, and add `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` and `HANDLER_PASSWORD`. Without `DATABASE_URL` everything runs on SQLite.
- `npm run seed` reseeds the database. Do it once after this build, because the schema changed. It takes the configuration and the recipe back to version 1 and empties the scoreboard and the rounds.
- `npm run dev` starts the backend on port 8000, the agent's AgentCore app on 127.0.0.1:8080 (stop `agentcore dev` first), the context layer on port 8006 and the dashboard on http://localhost:5173. Without `UNDERCOVER_GATEWAY_URL` the agent calls the app and the context layer directly, and without `UNDERCOVER_MEMORY_ID` it has no memory; `labs/week3day3.ipynb` creates the Gateway and the memory on AWS and writes both into `.env`. Run npm on Node 22.22.2 or later (`nvm use 22.23.4` here).
- Sign in as a handler. Dana Whitfield can sign off over the limit, start rounds and change settings; Marcus Oyelaran and Priya Raman can't.
- To work the queue: on the queue page, choose the claim agents at once and press Start. On Groq's free tier keep N at 1 or 2.
- To evaluate the agent: on the Scoreboard page, choose a set and N, and press Start.
- To improve the agent: on the Improvement page, start a round, and approve or reject each proposal. Raise the spending limit for each round on the Settings page first: the lab's $0.50 is sized for GPT-6 Luna, and a round on Qwen costs more.
- To run one claim: open it and press Run agent, or `uv run -m agent CLM-1001`.
- `npm run check` runs every check, the server, context and runtime groups' imports among them. It needs no `.env`.
- To serve the agent as Runtime does, with `npm run dev` stopped: `PYTHONPATH=src/undercover uv run --env-file .env --isolated --only-group runtime python -m runtime.main` (in PowerShell, `$env:PYTHONPATH="src/undercover"` first), with the backend running; post `{"operation": "health"}` to `http://127.0.0.1:8080/invocations`.
- `npm run build` builds the dashboard into `src/undercover/dashboard/dist`; then `uv run --env-file .env -m uvicorn backend.main:app` serves the app and the dashboard on port 8000. Deployment is in `docs/TECH_STACK.md`.

## The live trial

On 2026-11-11, on a reseeded database with the default model, a run capped at 5 claims worked CLM-1023, CLM-1013, CLM-1025, CLM-1004 and CLM-1005 on its own in about 21 minutes. It approved three and paid $375.00, and declined two. Nothing failed, and the other 20 claims stayed waiting. Each claim's worker read 6 to 8 sections of the wording and the manual.

On 2026-11-12, after the harness review, a reseeded run capped at 5 claims worked CLM-1023, CLM-1025, CLM-1013, CLM-1004 and CLM-1019 on its own in about 25 minutes, with no failures. It approved three and paid $268.00, declined one and referred one. The workers read 5 to 11 sections each, 7.6 on average.

On 2026-11-27, on Supabase after the durable-state build, a reseeded run capped at 5 claims worked CLM-1003, CLM-1006, CLM-1009, CLM-1010 and CLM-1014 in about 22 minutes, all approved, with no failures. CLM-1003 ($3,750) and CLM-1010 ($1,300) waited for sign-off and were paid after it, 6.7 and 8.3 seconds after the click; CLM-1006 and CLM-1009 were paid ($1,355). CLM-1014 was approved but left unpaid when a model call after its decision failed; that's fixed, and the next run paid it. A claim killed partway (CLM-1023) carried on with its thread in the next run, until Groq's daily token limit failed it. The details are in `docs/PLAN_DURABLE.md`, under "Live checks".

## Known limits

- The improver's live rounds haven't been run. They need a paid Groq tier (a round evaluates 75 to 150 claims), the Supabase Auth setup above, and a spending limit sized for Qwen. `data/models.json`'s reasoning efforts come from Groq's docs and haven't been tried against the API.
- The Python tests take about five minutes, most of it the round tests playing out whole evaluations through the API.

- Groq's free tier allows 8,000 tokens a minute and 200,000 a day on the default model: about five claims a day, a few minutes each. With several claim agents at once, most model calls hit the rate limit; the client and the dispatcher back off, and a claim still limited stays in progress for the next dispatch. A dispatch of 25 at once needs a paid tier (250,000 tokens a minute).
- The worker can misapply the deductible. In the 2026-11-12 trial it took the $50 deductible off CLM-1004, a Baggage Delay claim, though the manual's section 6 applies it only to Baggage and Personal Effects and to Emergency Medical. The policy's `deductible_applies_to` lists "baggage", which can be misread as covering Baggage Delay too.
- `uv run -m agent CLM-1001` works its claim beside whatever the agent's app is doing; the app's one-at-a-time rule covers dispatches, evaluations and rounds, not this.
- A sign-off or a send back whose call to the agent fails or times out still stands, and the app logs a warning. A signed-off claim the agent never resumed isn't saved to memory; a sent-back one is taken by the next dispatch.
- On Runtime the check for hidden instructions needs `MODEL_NAME`: `agentcore/agentcore.json` declares `GROQ_API_KEY`, not `OPENROUTER_API_KEY`, so the check can't reach GPT-6 Luna there. The deploy notebooks pass `MODEL_NAME`.
- On a distant Supabase (about 130 ms a round trip), a dashboard request takes 0.5 to 1.3 seconds, and a signed-off claim shows as paid after 7 to 8 seconds, not the brief's five.
- The Supabase advisor flags Row Level Security as off on the `undercover` tables. The Data API's roles can't use the schema, so nothing is exposed through it.

## Reviews

- **2026-11-12, the harness (`docs/HUMAN_REVIEW_HARNESS.md`).** Every check was green, but the code wasn't fit for a PR:
  - the agent was one file, with backend paths throughout it and a hard-coded URL
  - errors came back as strings to check
  - tools were built inside functions to capture their ids, where `ToolRuntime` was the built-in way
  - `run_queue` was a hand-written nudge loop
  - claim rules sat in the harness, including a match on the backend's text
  - the instructions were numbered scripts that copied the manual
  - the backend was one 508-line module, with a route calling a route and a dead route

  The cause: the process checked behavior, not design, and the standards said nothing about structure. The plan itself chose the closures and the scripted instructions without checking the framework, and each phase only added to one file. Fixed in `docs/PLAN_HUMAN_REVIEW_HARNESS.md`. `docs/CODE_STANDARDS.md` now has rules on structure, external services, the agent, instructions and the backend. `docs/PROCESS.md` now checks the framework's built-ins when planning, reviews each phase's diff before its commit, and ends every build with a review of the whole diff. Read both before the next build.
