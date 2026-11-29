# Plan: approvals that wait, and work that survives a restart

Built from `docs/DURABLE.md`, within `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and `docs/BRAND.md`, on top of the product described in `docs/STATUS.md`.

SIDENOTE (from the brief): For consistency with the course, please read `labs/week2day3.ipynb` and build the solution in the same style as the lab. Where the lab and this brief differ, follow the brief.

## What this build does

The pilot's claim worker is a `create_agent` that lives only as long as one Python call. If it approves a payout over $1,000, its work ends and the sign-off pays the claim. If it's stopped, its work is lost. This build makes the claim worker a LangGraph graph whose state is saved in Supabase after every step, so it can:

- stop at a payout over the limit, wait for a handler (minutes or days), and carry on to pay the claim as soon as the handler signs off
- carry on with a claim from its last saved step after a crash, a restart or Ctrl-C

Around that, it moves the backend's records to Supabase, adds the payout rules as a backend operation with a tool for the agent, traces each claim in Langfuse, and makes the agent a small web service of its own.

## Before we start

- **`DATABASE_URL` is missing from `.env`.** Your `.env` has `SUPABASE_DB_URL` and `SUPABASE_DB_PASSWORD`, but the brief and this plan use `DATABASE_URL`: the session pooler connection string from today's lab, with your password in it. Please add it as `DATABASE_URL=...` before Phase 2's live checks. Until then, everything runs on SQLite and the checks still pass.
- **The model stays on Groq.** `docs/TECH_STACK.md` says Groq (`qwen/qwen3.8-27b`, or `MODEL_NAME`). The brief's "needs no ... OpenRouter" is about Ed's build. Nothing here changes the model.

## How it follows the lab, and where it doesn't

The claim graph is built the way `labs/week2day3.ipynb` builds it: a `TypedDict` state with `add_messages`, plain node functions, conditional edges, `ToolNode` for the tools, a separate node that calls `interrupt()` and a separate node that pays, `PostgresSaver` with `setup()`, `durability="sync"` and `Command(resume=...)`. Where the brief differs, this plan follows the brief:

| The lab | This build, following the brief | Why |
|---|---|---|
| `decide` node: a structured-output call that turns the conversation into a decision | The model records its decision with the existing `record_decision` tool, and the graph reads the claim's status from the backend | The decision must be stored in the backend, which enforces the rules. A second model call would only repeat it |
| `after_decide` compares the payout with `APPROVAL_LIMIT` | The route after the agent asks the backend: a claim `awaiting_signoff` goes to the sign-off node, an approval in progress goes to `pay` | "never applies the limit itself" |
| `pay` inserts into a `payments` table directly | `pay` calls the backend's `pay_claim`, which treats a repeat as done | The agent only reaches records through the API |
| The handler's answer arrives as the resume value | The backend records the sign-off; the resume value only says who signed off, for the trace. The payment reads the sign-off from the backend | The sign-off must stand even if the agent can't be reached |
| The thread id is the claim id | Each attempt at a claim has its own thread id, stored on the claim | A claim that fails with an error starts afresh on a new thread; a stopped claim carries on with the same one |
| One `psycopg` connection | A `psycopg_pool.ConnectionPool` of at most 4, with the lab's three settings, in the `undercover` schema | The free plan's 15 connections, shared by every process |

## Layout

### Backend

| Module | Holds |
|---|---|
| `backend/main.py` | Builds the app, as now. At startup, creates the schema and tables if needed and seeds them |
| `backend/db.py` | The SQLAlchemy engine (Supabase when `DATABASE_URL` is set, otherwise the SQLite file in `UNDERCOVER_DB`), the `Db` dependency, `setting`, `record`, `now`. Pool of 4, no overflow. `search_path=undercover` on Postgres connections |
| `backend/tables.py` (new) | The SQLAlchemy Core `Table` definitions, in one `MetaData` |
| `backend/seed.py` (new) | Creating the tables and loading `data/` (never `data/evals/`). `uv run -m backend.seed` drops and reseeds; `npm run seed` runs it |
| `backend/payout_rules.py` (new) | UnderCover's payout rules, ported from `labs/week2day1_payout.py`: plain functions that take the policy, the plans and the approval limit, with no FastAPI and no file reads |
| `backend/payouts.py` (new) | The router for `calculate_payout` |
| `backend/agent_service.py` (new) | Every call from the backend to the agent's service, at `UNDERCOVER_AGENT` (default `http://127.0.0.1:8002`) |
| `backend/claims.py` | A claim's lifecycle, with the changes in Phase 3 |
| `backend/runs.py` | The runs, with the changes in Phase 3 |
| `backend/records.py`, `backend/models.py` | As now, plus the new request and response shapes |

The backend no longer imports `agent`. It hands work to the agent's service over HTTP, as it will in the cloud.

### Agent

| Module | Holds |
|---|---|
| `agent/api.py` | Every call to the backend, as now, plus `calculate_payout`, `create_run` and the new inputs |
| `agent/tools.py` | Every tool. Adds `calculate_payout`; drops `pay_claim` from the worker |
| `agent/claims.py` | UnderCover's rules after a worker: release an undecided claim, describe the outcome in one line. The "forgot to pay" rule goes, since paying is now a step of the graph |
| `agent/graph.py` (new) | The claim worker as a LangGraph graph: its state, its nodes and edges. The nodes take the place of the worker's middleware |
| `agent/checkpoints.py` (new) | The checkpointer: `PostgresSaver` on a pool of 4 in the `undercover` schema when `DATABASE_URL` is set, otherwise LangGraph's `InMemorySaver` |
| `agent/tracing.py` (new) | Langfuse: the callback and the session for one claim's thread, and `flush()`. Empty when the Langfuse keys aren't set |
| `agent/harness.py` | The model, the queue runner (still `create_agent`, with its middleware), `run_queue`, `run_claim`, `resume_claim`, and `recover`, which carries on with stopped and signed-off claims |
| `agent/service.py` (new) | The agent's web service on port 8002: a FastAPI app that runs harness entry points in the background |
| `agent/__main__.py` (new) | `uv run -m agent --cap N` or `uv run -m agent --claim CLM-1001`, in the foreground |

`load_dotenv` moves out of `agent/harness.py` (today it loads `.env` whenever the tests import the harness) into `agent/__main__.py`. The service gets `.env` from `uv run --env-file .env` in `npm run dev`, like the backend. So the tests never see `.env`.

### Dashboard and end-to-end tests

- `dashboard/src/api.ts`: the `Payment` and `Claim` types gain the sign-off time.
- `dashboard/src/ClaimPanels.tsx` / `ClaimPage.tsx`: after a sign-off the claim shows as in progress ("Paying after sign-off by ...") and refreshes until paid; the payment shows who signed off and when.
- `e2e/agent_stand_in.py` (new): a stand-in for the agent's service on port 8003 that records the calls it gets. `e2e/server.py` goes (see the review): the backend no longer runs the agent itself, so Playwright starts the backend with uvicorn.

## Design choices

### The claim graph

```
START → agent ⇄ tools
          │
          ├─ claim awaiting_signoff → sign_off (interrupt) → pay → END
          ├─ approval in progress   → pay → END
          └─ anything else          → END
```

- **State** (`ClaimState`): `messages` with `add_messages`, `claim_id` and `model_calls`. The claim's decision lives in the backend, not the state.
- **`agent` node:** calls the model with the claim tools bound, and the claim instructions as the system message. Adds 1 to `model_calls`, and raises `CallLimitReached` when the next call would be the 31st.
  - Built-in check: `recursion_limit` counts every super-step (agent, tools, pay), not model calls, so it can't say "30 model calls". A counter in the state is the plain way, and the checkpointer saves it with everything else, so a resumed claim keeps its count.
  - Retries: `add_node("agent", agent, retry_policy=RetryPolicy(...))`, LangGraph's built-in retry for a node, in place of `ModelRetryMiddleware`.
- **`tools` node:** `ToolNode(CLAIM_TOOLS, handle_tool_errors=...)`, LangGraph's built-in. The handler returns a `Refused` error's text to the model and re-raises anything else. That's the job `ToolErrorMiddleware` does today. The tools still read their claim from `ClaimContext` through `ToolRuntime`. The graph is built with `context_schema=ClaimContext`, and every `stream` passes `context=ClaimContext(claim_id)`.
- **Route after `agent`:** tool calls go to `tools`. Otherwise the route reads the claim from the backend. `awaiting_signoff` goes to `sign_off`, an approval still `in_progress` goes to `pay`, and anything else ends the graph. The graph never compares the payout with the limit.
- **`sign_off` node:** `interrupt({"claim_id", "payout", "reasons"})` and nothing before it, because LangGraph runs the node again from the top on resume, as the lab shows.
- **`pay` node:** `api.pay_claim(claim_id, payout)` and a step "Paid $1,250.00". The backend treats a repeat as done, so a crash mid-node is safe.
- **Steps on the claim:** `run_claim`/`resume_claim` stream the graph with `stream_mode="updates"` and post each message as a step, as `decide` does today.
- **Saving progress:** compiled with `checkpointer=checkpoints.checkpointer()`, run with `durability="sync"`.

### Stopping, failing and carrying on

Each attempt at a claim gets a new thread id, stored on the claim by `start_claim` / `take_claim`.

| What happened | What the claim looks like | What the agent does next time |
|---|---|---|
| Stopped partway (crash, restart, Ctrl-C) | `in_progress`, no decision, a saved thread | `recover` streams `None` on the same thread: LangGraph carries on from the last checkpoint. No release, so `failures` is unchanged |
| Stopped after an over-limit approval | `awaiting_signoff`, thread paused at `sign_off` | Nothing until a sign-off |
| Signed off while the agent was away | `in_progress`, approved, signed off, unpaid | `recover` resumes the thread with `Command(resume=...)`, and the graph pays |
| Failed with an error | The worker's `except Exception` releases it, as today: back to `waiting` with `failures + 1` | The next run takes it afresh, on a new thread |

Ctrl-C raises `KeyboardInterrupt`, which `except Exception` doesn't catch. So a stopped claim is left in progress, not released. That's the difference between "stopped" and "failed".

`recover()` runs first in `run_queue`, `run_claim` and `uv run -m agent`. It skips the claims this process is working right now (a small set in the harness, kept by `work`), because the agent's service can have a queue run and a sign-off in flight at once. A stopped queue run is finished by the next run: the backend's `start_run`/`create_run` returns the run still `running` instead of refusing, and the queue runner works it with its own cap and to-do list. The queue runner stays on `create_agent` without a checkpointer. Its plan is in the backend (to-do list, claims taken, cap), so a fresh conversation that's told the run's id and shown its to-do list carries on correctly, and the backend refuses `finish_run` while a claim is missed. That avoids replaying a half-finished `work_claim` call.

Only one agent process should work the queue at a time: the service from `npm run dev`, or `uv run -m agent`. This goes under Known limits in `docs/STATUS.md`.

### The backend's side

- **Sign-off** (`sign_off_claim`): records `signed_off_by` and `signed_off_at` on the claim and moves it from `awaiting_signoff` to `in_progress`. It saves and commits first, then a `BackgroundTasks` call to `agent_service.resume_claim(claim_id)`, so the backend doesn't wait for the payment. If the service can't be reached (`httpx.HTTPError`), the error is logged and the sign-off stands. That's the one exception handler the brief needs.
- **Pay** (`pay_claim`): a payout over the limit is refused unless the claim has a sign-off, whatever its status. A repeat payment of the same amount returns the claim. The payment row records `signed_off_by` and `signed_off_at` from the claim.
- **Decision** (`record_decision`): a repeat of the decision already recorded (same decision and payout) returns the claim, whatever its status now. A different decision on a decided claim is still a 409.
- **Payout operation:** `POST /api/policies/{policy_id}/payout`, `operation_id="calculate_payout"`, body `{benefit, lines, paid_by_others}`. Every field of every line is required (`quantity`, `nights`, `hours` included), following "no optional inputs". The approval limit comes from `company.json` in the settings table, and the plans from `plans.json`, not from module-level file reads. The agent's tool has its own copy of the input schema, with the lab's field descriptions for the model. It's a copy across a service boundary, not shared code.
- **Handing work to the agent:** `run_agent` and `start_run` record what they record today, then call the agent's service in the background (`agent_service.run_claim` / `agent_service.work_run`). `uv run -m agent --cap N` works in its own process, so it uses `create_run`, which only records the run. Both routes call one plain function.

### The database

- **SQLAlchemy Core** (`sqlalchemy` moves into the main dependencies). Each query is written once with `select`/`insert`/`update`. Three SQLite-only pieces must go:
  - `json_extract` in `list_claims`: read the customer's JSON and take the name in Python
  - `INSERT OR IGNORE` in `take_claim`: check first, then insert
  - `ORDER BY rowid` in `runs.py`: order by an explicit `position` or `started_at` column
- **One schema, `undercover`:** created at startup on Postgres (`CREATE SCHEMA IF NOT EXISTS`), and set as `search_path` in the connection's `options`. The table definitions carry no schema, so the queries are the same on SQLite. The checkpointer's pool uses the same `search_path`, so its tables land there too.
- **Connections:** backend engine `pool_size=4, max_overflow=0`. The agent's checkpointer pool `max_size=4`. The backend no longer imports the agent, so it holds only its own 4. With `npm run dev` (backend + agent service) that's 8 at most; with `uv run -m agent` as well, 12.
- **The URL:** `DATABASE_URL` is `postgresql://...`; `db.py` gives SQLAlchemy `postgresql+psycopg://...`, and the checkpointer uses it as it is.
- **Reseeding:** `npm run seed` drops and recreates UnderCover's tables and loads `data/`. It doesn't touch the checkpointer's tables, which belong to the agent. Old threads are only reachable through a claim's `thread_id`, which reseeding clears, so they're harmless.
- **Tests:** never set `DATABASE_URL`. A root `conftest.py` fixture removes it from the environment in case the shell has it, so the tests always use a temporary SQLite file and `InMemorySaver`.

### Tracing

`tracing.config(claim_id, thread_id)` returns `{"callbacks": [CallbackHandler()], "metadata": {"langfuse_session_id": f"{claim_id}/{thread_id}"}}`, or no callbacks when the Langfuse keys aren't set. `langfuse_session_id` in the metadata is Langfuse's built-in way to put LangChain traces in a session (it's read in `langfuse/langchain/CallbackHandler.py`). The first run and the resume after a sign-off use the same claim and thread, so they land in the same session. `flush()` runs when the CLI and the service shut down.

### The agent's service

`agent/service.py` is a FastAPI app with three operations, each starting harness work in a background task and returning 202:

| Method and path | operation_id | What it does |
|---|---|---|
| `POST /claims/{claim_id}/run` | `run_claim` | Work one claim in progress |
| `POST /claims/{claim_id}/resume` | `resume_claim` | Pick a signed-off claim back up and pay it |
| `POST /runs/{run_id}/work` | `work_run` | Work a run of the queue (a non-blocking lock skips a run it's already working) |

`npm run dev` gains `dev:agent`: `uv run --env-file .env -m uvicorn agent.service:app --port 8002`. `dev:backend` also gets `--env-file .env`. Both are `uv run` commands, so they work on Windows.

### The instructions

`backend/instructions/claim.md` drops the paragraph on `pay_claim`. It gains these points:

- work out an approval's payout with `calculate_payout` and record the payout it returns
- the system pays an approval once it's recorded, and a payout over $1,000 waits for a handler's sign-off, which the system enforces
- the turn limit is now 30 model calls

It stays a goal and its rules, pointing to the manual's sections. `queue.md` gains one line: a run may carry on a stopped run, whose to-do list it's given.

## Phases

### Phase 1: The payout rules, the payout tool and tracing

Port `labs/week2day1_payout.py` into `backend/payout_rules.py`, taking the plans and the approval limit as arguments. Add `calculate_payout` in `backend/payouts.py`. Add `api.calculate_payout` and the worker's `calculate_payout` tool, and update `claim.md` for the tool. Add `agent/tracing.py` and pass its config to the worker's `stream`. Move `load_dotenv` out of the harness.

- [x] `uv run pytest backend` has tests for `calculate_payout` that match the lab's results: the lab's suitcase and three T-shirts less $100 paid by others (on POL-2001: POL-2201 is in the lab's harder claims, not our data); electronics with and without Electronics Plus; hotel nights for 3 travelers; meals without receipts; cash over $100; the deductible on baggage but not on baggage delay; the trip-cost cap on cancellation; a payout below 0 becoming 0; and `needs_sign_off` at $1,000.00 (false) and $1,000.01 (true)
- [x] A test changes `payout_approval_limit` in the seeded settings and sees `needs_sign_off` follow it
- [x] `curl -X POST localhost:8000/api/policies/POL-2001/payout` with the lab's example (164.96: the suitcase, the T-shirts, less $100 and the $50 deductible) returns the same calculation and payout as `labs/week2day1.ipynb`
- [x] `curl localhost:8000/openapi.json` shows `calculate_payout` with an operation id, a summary and no optional fields in its request body
- [x] A stub-model test of the worker calls `calculate_payout`, then `record_decision` with its payout
- [x] A test confirms `tracing.config` gives no callbacks when the Langfuse keys aren't set, and a `CallbackHandler` with `langfuse_session_id` = `CLM-1001/t1` when they are (the handler is not called)
- [x] `grep -rn "load_dotenv" agent backend` finds it only in `agent/__main__.py` (nowhere until Phase 5)
- [x] `grep -rn "langfuse" agent backend` finds it only in `agent/tracing.py`
- [x] `grep -rn "week2day1_payout\|data/plans.json" backend agent` finds nothing: the rules read the plans from the settings
- [x] `npm run check:python` passes

### Phase 2: SQLAlchemy Core and Supabase

Add `sqlalchemy` (`uv add sqlalchemy`). Define the tables in `backend/tables.py`. Rewrite `db.py`, `claims.py`, `runs.py` and `records.py` on SQLAlchemy Core, removing the SQLite-only SQL. Add `backend/seed.py` and `npm run seed`. Add `--env-file .env` to `dev:backend`. Add the root `conftest.py` fixture that removes `DATABASE_URL`.

- [x] Every existing backend and agent test passes unchanged in what it checks, on SQLite
- [x] A test of `db.py` confirms the engine is SQLite on `UNDERCOVER_DB` without `DATABASE_URL`, and that a Postgres URL becomes `postgresql+psycopg://` with `search_path=undercover`, a pool size of 4 and no overflow (the engine is built, not connected)
- [x] `grep -rn "sqlite3\|json_extract\|INSERT OR IGNORE\|rowid" backend --include=*.py` finds nothing outside tests
- [x] `grep -rn "DATABASE_URL" backend agent` finds it only in `backend/db.py` (and `agent/checkpoints.py` from Phase 4)
- [x] With `DATABASE_URL` in `.env`: `npm run seed` succeeds. Through the Supabase MCP server, `list_tables` on the `undercover` schema shows UnderCover's tables, and `SELECT count(*) FROM undercover.claims` gives 25
- [x] `npm run seed` a second time succeeds and still gives 25 claims, all waiting
- [x] `npm run dev`, then `curl localhost:8000/api/claims` returns the 25 claims from Supabase, and `curl localhost:8000/api/claims/CLM-1001` returns Maya Patel's trip delay
- [x] `npm run check:python` passes with `.env` moved out of the way

### Phase 3: The backend's side of durability

Add `thread_id`, `signed_off_by` and `signed_off_at` to claims, and `signed_off_at` to payments. `start_claim` and `take_claim` take `{thread_id}`. Make `record_decision` and `pay_claim` treat a repeat as done. Change `sign_off_claim` to record without paying, and to call the agent's service. Add `backend/agent_service.py`. `run_agent` and `start_run` hand work to the service. Add `create_run`. A run still `running` is returned instead of refused. Remove the `agent.harness` imports from the backend.

- [x] A test signs off a $1,250 approval as HND-01: the claim is `in_progress` with `signed_off_by` and `signed_off_at`, there is no payment, and `agent_service.resume_claim` was called with the claim id (patched)
- [x] A test signs off while `agent_service` raises `httpx.ConnectError`: the sign-off is saved and the response is 200
- [x] A test pays that claim after the sign-off: one payment of $1,250.00 with HND-01 and the sign-off time, and the claim is `decided`
- [x] Tests refuse a payout over the limit with no sign-off, both while `awaiting_signoff` and if the claim were somehow `in_progress` without one
- [x] Tests: the same decision recorded twice returns the claim with one decision; a different decision on a decided claim is a 409; the same payment twice returns the claim with one payment row; a different amount is still a 422
- [x] A test confirms `start_claim` and `take_claim` store the thread id
- [x] Tests confirm `run_agent` and `start_run` return 202 and call `agent_service.run_claim` / `agent_service.work_run` (patched), and `create_run` records a run without calling the service
- [x] A test confirms `start_run` and `create_run` return the run still `running` rather than a 409, without making a new one
- [x] `grep -rn "from agent\|import agent" backend` finds nothing
- [x] `grep -rn "UNDERCOVER_AGENT\|8002" backend` finds them only in `backend/agent_service.py`
- [x] `npm run check:python` passes

### Phase 4: The claim graph

Add `agent/checkpoints.py` and `agent/graph.py`. Drop `pay_claim` from `CLAIM_TOOLS`, and the forgot-to-pay rule from `agent/claims.py`. Update `claim.md`. Rewrite `run_claim` around the graph, and add `resume_claim(claim_id)`. The tests use the real graph with a stub model and `InMemorySaver`.

- [x] A stub run that declines leaves the claim `decided`, with each tool call recorded as a step in order
- [x] A stub run that approves $250 (under the limit) passes through `pay` and leaves the claim `decided` with one payment. The stub never calls a pay tool
- [x] A stub run that approves $1,250 stops at `sign_off`: `get_state(config).next == ("sign_off",)`, the claim is `awaiting_signoff`, and there's no payment
- [x] After a sign-off through the backend, `resume_claim` carries the same thread on to `pay`: one payment with the handler and the time, and the model was not called again
- [x] Calling `resume_claim` a second time leaves one payment
- [x] A stub that raises `KeyboardInterrupt` on its third call leaves the claim `in_progress` with `failures` 0. A new graph on the same `InMemorySaver` carries on from the saved checkpoint with `stream(None, ...)`: the earlier tool calls aren't repeated, and the claim ends with one decision and `failures` 0
- [x] A stub that raises `RuntimeError` releases the claim to `waiting` with `failures` 1, and the next attempt gets a new thread id
- [x] A backend refusal (a 409 from `record_decision`) reaches the model as a `ToolMessage`, and the run goes on
- [x] A stub that never stops calling tools is stopped at 30 model calls and the claim is released
- [x] A test confirms the agent node has a retry policy, and `checkpoints.checkpointer()` is an `InMemorySaver` without `DATABASE_URL`
- [x] `grep -rn "pay_claim" agent/tools.py backend/instructions` finds nothing
- [x] `grep -rn "1000\|1,000\|approval_limit\|payout_approval" agent` finds no comparison with the limit: only the instructions' wording, if any
- [x] `grep -rn "create_agent" agent` finds it only for the queue runner in `agent/harness.py`
- [x] `npm run check:python` passes

### Phase 5: The agent's service, recovery and the command line

Add `recover()` to the harness and call it first in `run_queue`, `run_claim` and the CLI. Teach the queue runner to carry on a stopped run. Add `agent/service.py`, `agent/__main__.py` and `dev:agent` in `package.json`. Flush the traces on shutdown.

- [x] A test with a claim stopped partway (in progress, saved thread, no decision): `recover()` finishes it on the same thread with `failures` unchanged and one decision
- [x] A test with a claim signed off while the agent was away: `recover()` resumes it and it's paid once
- [x] A test of `run_queue` on a run left `running` with two claims taken and a to-do list: the runner is told the run id and the to-do list, and the backend finishes the run within its original cap
- [x] Tests of the service with FastAPI's `TestClient` and the harness patched: each operation returns 202 and starts the right harness call, and a second `work_run` for the run it's working doesn't start another
- [x] `curl localhost:8002/openapi.json` shows an operation id and a summary for each operation
- [x] `npm run dev` starts the backend on 8000, the agent's service on 8002 and the dashboard on 5173. `curl -X POST localhost:8002/claims/CLM-0000/run` returns 202. The log shows the background task's error, and the service keeps running
- [x] `uv run -m agent --help` shows `--cap` and `--claim`
- [x] `grep -rn "UNDERCOVER_AGENT" agent dashboard` finds nothing: only the backend calls the service
- [x] `npm run check:python` passes

### Phase 6: The dashboard, the end-to-end tests, the live trial and the documents

Update the claim page for a sign-off that leaves the claim in progress until paid, with the handler and the time on the payment. Add `e2e/agent_stand_in.py` on port 8003 to `playwright.config.ts`, and point the e2e backend's `UNDERCOVER_AGENT` at it. Then the live checks, and the documents.

- [x] Vitest: after a sign-off the claim shows In progress with "Signed off by HND-01 on ... The agent is paying it.", and a paid claim shows the payment with the handler and the time. `npm run check:ts` passes with 80% coverage and no `any`
- [x] E2e: an approval of $1,250 through the API waits for sign-off; signing off in the dashboard shows it in progress; the stand-in on 8003 has received `POST /claims/<id>/resume`; paying through the API then shows it paid with the handler and the time
- [x] The existing e2e tests pass, with runs still driven through the API and nothing reaching port 8002
- [x] `mv .env .env.away && npm run check; mv .env.away .env`: `npm run check` is green with no Supabase, Langfuse or model provider
- [x] Live trial (by hand, default model): `npm run seed`, `npm run dev`, a run capped at 5 claims works five claims (see "Live checks" below)
- [ ] A claim over the limit waits for sign-off. Signed off in the dashboard through the Playwright MCP server, it shows as paid within five seconds, with the handler and the time (**not met**: held and paid with the handler and the time, but after 6.7 and 8.3 seconds; see "Live checks" below)
- [ ] The kill test: `uv run -m agent --cap 5` (with `npm run dev`'s agent service idle), stopped with Ctrl-C after a claim's first steps. That claim stays in progress with its thread. `uv run -m agent --cap 5` again carries on with the same thread (the same `thread_id` on the claim, and new checkpoints under it in `undercover.checkpoints`), with `failures` unchanged and one decision (**partly met**: stopped by a kill, the claim carried on on its thread until Groq's daily token limit failed it; Ctrl-C needed a fix, not yet rerun live; see "Live checks" below)
- [x] During the live run, `SELECT count(*) FROM pg_stat_activity WHERE usename = 'postgres'` through the Supabase MCP server never shows more than 12 (4 at the start, 8 during the run and after it, in three samples)
- [ ] Through Langfuse's API, the held claim's session (`<claim>/<thread>`) has traces from before and after the sign-off (**not met**: only the trace after the sign-off was in the session; fixed, not yet rerun live; see "Live checks" below)
- [x] `docs/SPEC.md`'s "Running the queue" describes the wait for sign-off and carrying on after a stop; its Rules are unchanged (`git diff docs/SPEC.md` touches only that section)
- [x] `docs/TECH_STACK.md` describes the claim graph, the checkpointer, SQLAlchemy Core and Supabase, Langfuse, the agent's service and `UNDERCOVER_AGENT`. `docs/PROCESS.md` describes `npm run seed` and the three processes `npm run dev` starts. `docs/STATUS.md` describes the product as it now is, with the live trial and the known limits (one agent process at a time)

### Phase 7: Review before handover

Review the whole build's diff (`git diff <first commit of this build>^`) against `docs/CODE_STANDARDS.md`, as the PR reviewer will. Write each finding and its fix here, then run `npm run check` and report the results. Look especially for:

- the backend's URL, the agent's URL or `DATABASE_URL` read in more than one place
- a second way of reaching the database or the checkpointer
- the payout limit applied anywhere in the agent
- hand-written retries, error handling or loops where `RetryPolicy`, `ToolNode(handle_tool_errors=...)`, the checkpointer or `interrupt()` already do the job
- claim rules in `agent/graph.py` or `agent/harness.py`
- instructions that script steps or copy the manual
- code only the tests use, or dead operations (`release_claim`, `pay_claim` and the rest must each still have a caller)

- [x] Findings and fixes written below
- [x] `npm run check` passes, and the review finds nothing left to fix

#### Review before handover

Reviewed `git diff 4dc66f9^` against `docs/CODE_STANDARDS.md`.

1. **Defensive code for a case that can't happen.** `harness.carry_on` gave a claim with no thread a new one, which the backend would never have known about. Every start now needs a thread id, and older claims can't exist without a reseed (the schema changed). Fixed: the fallback is gone.
2. **`getattr` where the type is known.** `graph.after_agent` read `tool_calls` with `getattr`; the last message is always the agent node's reply. Fixed: `isinstance(last, AIMessage)`.
3. **The same setting in two places.** `RETRY_DELAY` was in both `agent/harness.py` and `agent/graph.py`. Fixed: the queue runner's middleware uses `graph.RETRY_DELAY`.
4. **A file that does nothing.** `e2e/server.py` only ran uvicorn once it no longer switched the queue runner off. Fixed: deleted; Playwright runs `uv run -m uvicorn backend.main:app --port 8001`.
5. **A business value copied into code.** The payout rules had the meal allowance ($35) as a constant, though it's in `data/company.json`. Fixed: `work_out_payout` takes the company settings and reads both the meal allowance and the approval limit from them.

Looked at and kept, with the reason:

- `DATABASE_URL` and the `undercover` schema are read in `backend/db.py` and in `agent/checkpoints.py`. They are two services that share one database, as the brief asks (the checkpointer in the same database and schema), and each reads it from one module.
- The payout tool's input schema (`agent/tools.py`) copies the backend's `Line`/`Benefit` across the service boundary; the agent never imports the backend. The tool's copy carries the descriptions for the model.
- `harness.keep_going` compares a message's text with `NUDGE`, but that is the harness's own message, not another service's.
- `backend/agent_service.send` catches `httpx.HTTPError`: the brief asks that a sign-off stand if the agent can't be reached.
- The hotel ($350 a night) and cash ($100) limits stay as constants: they come from the wording, not from `data/company.json`.

After the fixes, `npm run check` passed in full: ruff, pyright and 137 pytest tests (99% coverage), ESLint, Prettier, tsc and 17 vitest tests (97.5%), and 6 Playwright tests. A second pass over the diff found nothing left to fix.

#### Live checks, 2026-11-27

On Supabase (direct connection, about 130 ms a round trip from here), Langfuse Cloud and `qwen/qwen3.8-27b` on Groq. The sign-off ran as a Playwright script (`chromium` from `@playwright/test`) against the dashboard on 5173, since this session has no Playwright MCP server.

- **Seeding.** `npm run seed` twice: 25 claims, all waiting, 50 policies, 4 settings. `list_tables` shows the 11 tables and LangGraph's 4. The dashboard and `curl` served them from Supabase; CLM-1001 is Maya Patel's trip delay.
- **The live run.** RUN-56fe9623, capped at 5, worked CLM-1003, CLM-1006, CLM-1009, CLM-1010 and CLM-1014 in about 22 minutes, all approved, with no failures. CLM-1003 ($3,750, a $3,800 bill less the $50 deductible) and CLM-1010 ($1,300) waited for sign-off; CLM-1006 ($425) and CLM-1009 ($930) were paid. The summary got two details wrong: it said CLM-1003 was still waiting (it had been paid during the run) and that 19 claims were left (there were 20).
- **Sign-off.** CLM-1003, signed off as HND-01 during the run: "Paid $3,750.00 on 2026-11-27, signed off by HND-01 on 2026-11-27 at 22:54 UTC" after 6.7 seconds. CLM-1010, after the restart: paid after 8.3 seconds. The agent paid in 4 to 5 seconds from the sign-off; the rest is the click's own request and the dashboard's refresh, each of which takes 0.5 to 1.3 seconds on this connection, since every request makes several round trips to Supabase. Not fixed: see "Decisions for you to review".
- **Connections.** 4 at the start, then 8 (6 of ours, idle, and Supabase's `mgmt-api` and `pg_net`).
- **The kill test.** A kill (SIGKILL) during CLM-1023's first steps left it `in_progress`, `failures` 0, with 8 checkpoints on thread 65427a6a. The next `uv run -m agent --cap 5` carried on with it on the same thread, without repeating its steps, until Groq's daily token limit (200,000) failed it; it went back to the queue with `failures` 1, as an error should. The rest of the kill test waits for Groq's limit to reset.
- **Row Level Security.** The Supabase advisor flags RLS off on the 15 tables in `undercover`. The `anon`, `authenticated` and `service_role` roles have no `USAGE` on the schema, so the Data API can't reach them. Left for the student (the advisor's SQL enables RLS without policies).

Found and fixed:

6. **An approved claim left unpaid.** CLM-1014 recorded its approval ($605), then the model tried to change it (refused), and its next call was too large for Groq's per-minute limit (7,203 tokens of 7,000). The retry policy gave up, `work()` caught the error, and `settle` left the decided claim alone: approved, in progress and unpaid. Recovery would have hit the same oversized call. Fixed: once `record_decision` has succeeded on the thread, the agent node returns without calling the model, and the claim goes on to sign-off or payment as the backend has it (`graph.decided`). That also saves a model call per claim. The next run paid CLM-1014 without a model call. Tests: `test_an_approval_within_the_limit_is_paid_by_the_graph` now expects one model call; `test_a_claim_stopped_after_its_decision_is_paid_without_the_model`.
7. **A claim worked from the queue runner was not in its Langfuse session.** The runner calls the worker from its `work_claim` tool, so LangChain made the worker's trace a child of the runner's run, and Langfuse takes the session only from a root. Resumes (from the service) were in their sessions; first passes from a run weren't. Fixed: `harness.advance` runs the graph in a fresh `contextvars.Context`. Test: `test_a_claim_worked_inside_a_run_is_its_own_trace`. Every trace since has its session, but no claim has yet been worked from a run with the fix.
8. **Ctrl-C didn't stop the queue runner partway through a claim.** The runner's tool node works each claim in a thread, and LangGraph waits for its tasks before the `KeyboardInterrupt` reaches the caller, so Ctrl-C took effect only once the claim was finished. Shown with a probe: a 6-second tool in `create_agent` with SIGINT at 2 seconds stopped at 6 seconds. Fixed: `uv run -m agent` sets a SIGINT and SIGTERM handler that flushes the traces and ends the process at once, as a crash would; every step is already saved. The same probe with the handler stopped at once. Test: `test_ctrl_c_ends_the_command_line_at_once`. (`--claim` works in the main thread and was never affected.)

Also found: the direct connection string (`db.<ref>.supabase.co`) has only an IPv6 address, and once the backend failed to start with "Network is unreachable" while this machine's IPv6 route dropped. The session pooler string is IPv4.

## Decisions for you to review

1. **The backend hands all agent work to the agent's service**, not only sign-offs. Today the backend runs the agent in its own process. Keeping that for "Run agent" and "Start" while sign-offs go to the service would be two ways of running the agent. With one way, the backend never imports the agent, and the connection budget is simple (4 per process). The cost is a second operation, `create_run`, for the command line, which works runs in its own process.
2. **Recording the decision with the `record_decision` tool, not the lab's structured-output `decide` node.** The backend has to hold and check the decision anyway, and this saves a model call per claim.
3. **A new thread for each attempt, stored on the claim**, rather than the lab's thread per claim. A claim that fails starts afresh, as the brief asks, and a stopped one carries on with its own thread.
4. **The queue runner carries on a stopped run in a fresh conversation** instead of resuming its own checkpointed conversation. Its whole plan is already in the backend, and replaying a half-finished `work_claim` call would only meet refusals.
5. **`InMemorySaver` when `DATABASE_URL` isn't set.** The agent then still works locally on SQLite, like the backend, and the tests need no flag. Without Supabase, a restart loses the agent's progress.
6. **A model-call counter in the graph's state** for the limit of 30, because `recursion_limit` counts every step, not model calls.
7. **The sign-off misses five seconds on this connection** (6.7 and 8.3 seconds). The agent's part is 4 to 5 seconds; each request makes several round trips to Supabase at about 130 ms. Options: drop `pool_pre_ping` (one round trip per request), read a claim with fewer queries, or accept it as the cost of a distant database. Left for you to choose.
