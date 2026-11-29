# Plan: a swarm of claim agents and a scoreboard

Built from `docs/SWARM.md`, within `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and `docs/BRAND.md`, on top of the product described in `docs/STATUS.md`.

SIDENOTE (from the brief): For consistency with the course, please read `labs/week2day4.ipynb` and build the dispatcher in the same style as the lab. Where the lab and this brief differ, follow the brief. Include this sidenote in your plan too.

## What this build does

Today one model, the queue agent, plans a run as a to-do list and hands the claim agent one claim at a time, so a queue of 25 takes over ten minutes and nobody can say how well the agent does without reading traces. This build:

- replaces the queue agent with a **dispatcher**: a LangGraph graph with no model that lists the claims and works up to N of them at once, each with the claim agent exactly as it is today (its own thread, its saved progress, its pause for a sign-off)
- puts problems right without a model: rate limits and timeouts wait and carry on as the same attempt, other errors go back to the queue and are tried once more in the same dispatch
- records the **tokens, cost and time** of every claim, with the dispatch or evaluation it happened in
- adds **evaluations** that work copies of a labelled set through the same dispatcher, and a **Scoreboard** page with the lab's measures
- keeps the agent **on Groq** (`qwen/qwen3.8-27b`, or `MODEL_NAME`), by the student's decision, in place of the brief's GPT-6 Luna on OpenRouter

## Before we start

- **The model stays on Groq (decided).** Item 8 of the brief asks for GPT-6 Luna on OpenRouter in place of "DeepSeek V4.1 Flash", which is Ed's build. The student has decided to keep ours on Groq: `qwen/qwen3.8-27b` by default, or the model in `MODEL_NAME`, through `ChatOpenAI` on `https://api.groq.com/openai/v1` with `GROQ_API_KEY`, as `docs/TECH_STACK.md` says today. That changes two other things:
  - **Cost.** Groq reports tokens on each reply (`usage_metadata`) but not a cost, the way OpenRouter's `usage.cost` does. So the agent works out each call's cost from its tokens and Groq's published price per million input and output tokens, held in one constant (`PRICES`) next to the model in `agent/harness.py` and looked up on Groq's pricing page when this is built. A model missing from `PRICES` records a cost of 0, and `docs/STATUS.md` says so.
  - **Reasoning effort.** The agent sets none, as today, and each run records its effort as `"none"`.
- **Groq's free tier and the live runs.** Groq's free tier allows about 200,000 tokens a day on the default model (`docs/STATUS.md`, Known limits), a little over one run of five claims, and limits tokens per minute. The brief's live runs work about 80 claims, 25 at a time. On the free tier they'd use up the day's tokens in the first dispatch and hit rate limits at every N above 1 or 2. That does check the retries, but it won't produce the brief's timings or scoreboard. Before Phase 6, either move Groq to a paid tier, or we agree on smaller live runs (see Phase 6).
- **`e2e/run.spec.ts` doesn't exist here.** Our run tests are in `e2e/harness.spec.ts`; the scoreboard's end-to-end test follows its pattern.
- **"Rules 10 and 13" of `docs/CODE_STANDARDS.md`.** Ours numbers only rules 1 to 7, then bullets. Following the intent, Phase 6 updates the rule that names the agent's four parts (adding `agent/dispatcher.py` as the fifth) and the LangChain rule whose examples (`after_model` with `jump_to`, middleware for retries) describe the queue agent, which goes.
- **The live checks need two MCP servers that aren't connected in this session:** Playwright and Supabase. Please connect them before Phase 6. Without them I'd use a scripted Playwright run and a `pg_stat_activity` query over `DATABASE_URL`, and say so.
- **Spend.** The live runs work about 80 claims on Groq (two dispatches of the queue, an evaluation of 25 and one of 5). That's free within the free tier's limits above. On a paid tier, the cost shows up in the run panel and on the Scoreboard.

## How it follows the lab, and where it doesn't

The dispatcher is built as `labs/week2day4.ipynb` builds it: a `TypedDict` state, a `list_claims` node, a conditional edge `fan_out` that returns one `Send("work_claim", ...)` per claim, a `work_claim` node with a `RetryPolicy`, `max_concurrency` in the config, and no model. Scoring uses the lab's `is_right` and `mistake_cost` rules and its run measures. Where the brief differs, this plan follows the brief:

| The lab | This build, following the brief | Why |
|---|---|---|
| `work_claim` runs the agent and returns its result into `results` with `operator.add` | `work_claim` calls one harness function, `harness.work_in_run(claim_id, run_id)`; results live in the backend, so the state has no `results` | Records survive a restart; the backend is the source of truth. One function is the only seam to the claim agent, for the cloud later |
| The whole swarm runs on one thread | Each claim keeps its own thread; the dispatcher has no checkpointer | A claim can wait days for a sign-off. One shared thread would pause the whole dispatch at one `interrupt()` |
| `RetryPolicy(max_attempts=3)` retries any error | `RetryPolicy(retry_on=(ModelRateLimitError, ModelTimeoutError))`, and an `error_handler` on the node for what's left | Only provider limits are worth waiting out; other errors fail the claim as today. No error stops the dispatch |
| Langfuse puts the whole run in one trace (`run_name`) | Each claim keeps its own session; every trace is tagged with the run id (`langfuse_tags`) | One trace per claim stays readable; the tag finds the run together |
| Scores computed in pandas from the in-memory `labels` | Scored in the backend from its own records and the answer key table | The agent's service never sees the handlers' decisions |
| Cost summed from OpenRouter's `response_metadata["token_usage"]["cost"]` after the run | Cost worked out from each Groq reply's tokens and Groq's prices, recorded per model call from the claim graph's model node | We stay on Groq, which reports tokens but not a cost. Each run's totals include failed attempts |
| The model is GPT-6 Luna on OpenRouter at `reasoning_effort="low"` | The model stays `qwen/qwen3.8-27b` on Groq, with no reasoning effort | The student's decision |

## Layout

### Agent

| Module | Holds |
|---|---|
| `agent/dispatcher.py` (new, the fifth part) | The dispatcher graph: `Dispatch` state, `list_claims`, `fan_out`, `work_claim` with its `RetryPolicy` and `error_handler`, and `dispatch(run_id, concurrency)` that invokes it with `max_concurrency` |
| `agent/harness.py` | The model (Groq, as now) with its `PRICES` and `cost(model, input_tokens, output_tokens)`; `work_in_run` (the dispatcher's one entry point); `run_claim`, `resume_claim` and `recover`, as now; and the shared `work`/`advance`/`carry_on` that run a claim's graph and record its time. The queue runner, its middleware, `keep_going`, `opening_message` and `run_queue` go |
| `agent/claims.py` | UnderCover's rules around a claim: `settle` as now; `to_dispatch(claims)` (in-progress and waiting claims, oldest submitted first); `held(claim)` (an approval waiting for a sign-off) |
| `agent/graph.py` | As now, plus the model node records each call's usage, and `build` takes the saver it's given |
| `agent/checkpoints.py` | One shared pool per process (`pool()`, cached, at most 4 connections, waiting for a connection rather than failing), and `saver()`: a fresh `PostgresSaver` on that pool for each claim run, or the shared `InMemorySaver`. `clear(thread_id)` deletes a thread's progress |
| `agent/tools.py` | The claim worker's tools; `ClaimContext` gains `run_id`. The queue tools, `RunContext` and `TodoItem` go |
| `agent/tracing.py` | `config(claim_id, thread_id, run_id)` adds `langfuse_tags: [run_id]` when there is a run |
| `agent/api.py` | Every backend call, with the new operations below; the to-do, cap and summary calls go |
| `agent/service.py` | `POST /dispatches` and `POST /evaluations` (409 while a run is going), and `resume_claim`/`run_claim` as now. At startup it marks any running run as stopped |
| `agent/__main__.py` | `uv run -m agent CLM-1001` works one claim. The queue form goes |

### Backend

| Module | Holds |
|---|---|
| `backend/runs.py` | Dispatches and evaluations as runs: start routes that hand them to the service, `create_dispatch`, `add_run_claim`, `finish_run`, `fail_run`, `stop_runs`, `get_run`, `get_latest_dispatch`, and the run's summary built from records |
| `backend/evaluations.py` (new) | `create_evaluation` (copies a set's claims for a run), `list_evaluations` and `get_evaluation` for the scoreboard. The only module besides `seed.py` that reads the answer key |
| `backend/scoring.py` (new) | The lab's measures as plain functions, like `payout_rules.py`: `is_right`, `mistake_cost`, `measures(rows)`. No FastAPI, no tables |
| `backend/usage.py` (new) | `record_usage` and `record_work` routes, and `totals(db, ...)`: cost, tokens and seconds for a run or a claim |
| `backend/claims.py` | As now, plus: the queue leaves out copies, and a sign-off on a copy is refused |
| `backend/agent_service.py` | Adds `start_dispatch(concurrency)` and `start_evaluation(...)`, which raise `AgentBusy` (409) or `AgentUnavailable` instead of logging and carrying on |
| `backend/tables.py`, `seed.py`, `models.py`, `db.py`, `records.py` | New tables and shapes; seeding loads the answer key and the held-out claims and drops the old `todos` table; the engine waits for a connection; the instructions drop `queue` |

`backend/instructions/queue.md` goes.

### Dashboard and end-to-end tests

| File | Holds |
|---|---|
| `dashboard/src/RunPanel.tsx` | N (1 to 25, starting at 3), Start, the refusal or "the agent's service isn't running", and the latest dispatch: its claims and where each stands, its model cost and time, and its summary when it finishes |
| `dashboard/src/Scoreboard.tsx` (new) | The start form (set, whole or tiny, N) and the list of evaluations, newest first, with every measure |
| `dashboard/src/EvaluationPage.tsx` (new) | One evaluation's claims: the handler's decision and payout beside the agent's, misses marked, each linked to its page |
| `dashboard/src/ClaimPage.tsx` | No sign-off form on a copy; it says which evaluation it belongs to |
| `dashboard/src/Instructions.tsx` | The claim agent's instructions only |
| `dashboard/src/api.ts`, `format.ts`, `App.tsx` | The new calls and types, labels, and the Scoreboard route and nav link |
| `e2e/agent_stand_in.py` | Records each call's path and JSON body, so a test can check N |
| `e2e/harness.spec.ts` → `e2e/runs.spec.ts`, new `e2e/scoreboard.spec.ts` | Starting a dispatch and an evaluation reaches the stand-in with N; the scoreboard shows an evaluation played out through the API. The to-do test goes |

## Design choices

### The dispatcher

```python
class Dispatch(TypedDict):
    run_id: str
    claims: list[str]

class Work(TypedDict):
    run_id: str
    claim_id: str
```

- `list_claims` asks the backend for the run. For a dispatch it lists the queue and keeps `claims.to_dispatch(...)`: every claim in progress and every waiting claim, oldest submitted first (`submitted_on`, then id; `ClaimSummary` gains `submitted_on`). For an evaluation it takes the run's copies that are still waiting. Claims waiting for a sign-off are left alone.
- `fan_out` returns `[Send("work_claim", Work(run_id=..., claim_id=c)) for c in claims]`, as in the lab.
- `work_claim` calls `harness.work_in_run(claim_id, run_id)`. If that leaves the claim back in the queue after its first failure, the node returns `Command(goto=Send("work_claim", same work))`, so the same dispatch tries it once more. **Trade-off:** LangGraph runs that Send in the next step, after the current claims finish, so a retried claim goes last. That's LangGraph's own routing, with no loop of ours; a loop inside the node would retry sooner but is hand-written machinery.
- `work_claim` has `retry_policy=RetryPolicy(retry_on=(ModelRateLimitError, ModelTimeoutError), initial_interval=..., max_attempts=3)` and `error_handler=left_for_next_dispatch`, which takes the `NodeError`, records a step on the claim ("Left in progress for the next dispatch: ...") and returns `{}`. I checked both in the installed LangGraph 1.2.12 (`add_node(..., error_handler=...)` and `langgraph.errors.NodeError`) and LangChain Core 1.6.5 (`langchain_core.exceptions.ModelRateLimitError`, `ModelTimeoutError`; `langchain_openai` raises subclasses of them). Phase 2 has a test showing the handler runs only after the retries are spent.
- `dispatch(run_id, concurrency)` compiles the graph with no checkpointer and invokes it with `{"max_concurrency": concurrency}`. It saves no progress of its own: the next dispatch lists whatever a stopped one left.

### The harness function the dispatcher calls

`work_in_run(claim_id, run_id)` is the one place the dispatcher touches the claim agent. It reads the claim, records it with the run (`add_run_claim`, which counts a repeat as done), then:

- a waiting claim starts on a new thread (`start_claim`), as `run_claim` does
- a claim in progress carries on, as `carry_on` does today: a signed-off unpaid claim resumes with its sign-off; otherwise it carries on from its saved step, or opens a fresh one if none was saved

`recover()` stays as we built it in the durable-state build. `run_claim` (the claim page's Run agent, and `uv run -m agent CLM-1001`) still calls it first, so it carries on claims stopped partway or signed off while the agent was away, then works the named claim. It and `work_in_run` share `carry_on`, so a claim is carried on the same way from either. The dispatcher doesn't call `recover()`, because its own listing already includes every claim in progress and works them N at a time. `recover()` never sees evaluation copies, since the queue's listing leaves them out.

`work` refuses to start a claim this process is already working (the `working` set, checked and added under its lock). That's how a dispatch skips a claim the service is resuming after a sign-off, and how a sign-off arriving mid-dispatch can't resume the same thread twice.

In `work`, `ModelRateLimitError` and `ModelTimeoutError` are re-raised without settling the claim, so the dispatcher's retry carries it on from its last saved step, as the same attempt (`failures` unchanged). Any other error settles it as today (`claims.settle`: back to the queue, or left for a handler after two). The backend counts a repeat decision or payment as done, so a retry can never decide or pay twice.

For an evaluation, once the claim's graph stops, if the copy is held for a sign-off (`claims.held`), the harness clears its saved progress with `checkpoints.clear(thread_id)` (LangGraph's `delete_thread`). The scoreboard counts it as finished.

### Cost and time

- **Model calls.** The claim graph's model node, after each reply, calls `api.record_usage(claim_id, run_id, model, input_tokens, output_tokens, cost)` with the tokens from `reply.usage_metadata`, Groq's model name from `reply.response_metadata["model_name"]`, and the cost from `harness.cost(...)`, which applies `PRICES`. The graph gets the cost function when it's built, beside the model, so `graph.py` doesn't import the harness. `run_id` reaches the node through `ClaimContext` and LangGraph's `Runtime`, the same way the tools get the claim id.
- **Time.** `work` times each pass through the claim's graph and records it with `api.record_work(claim_id, run_id, started_at, seconds)` in a `finally`, so failed attempts count. A pass ends at the sign-off's `interrupt()`, and the pay after a sign-off is a pass of its own, so the wait for a handler is never counted.
- **No run.** A claim worked from its page, from `uv run -m agent CLM-1001` or after a sign-off has `run_id` null. Those calls are recorded too, against no run.
- **Tables:** `usage` (claim, run, at, model, tokens in and out, cost) and `work_times` (claim, run, started_at, seconds). `run_id` is a required input that may be null, so the operations keep "no optional inputs".

### Runs: dispatches and evaluations

One `runs` table for both, so cost and time have one `run_id` to point at:

| Column | |
|---|---|
| `run_id`, `position` | as now |
| `kind` | `dispatch` or `evaluation` |
| `concurrency` | N |
| `status` | `running`, `finished`, `stopped` or `failed` |
| `model`, `reasoning_effort` | from the agent: the Groq model, and `"none"`, since the agent sets no reasoning effort |
| `eval_set`, `tiny` | for an evaluation: `evaluation` or `held_out`, and whether it's the five `tiny` claims; null for a dispatch |
| `started_at`, `ended_at`, `error` | as now |

`run_claims` becomes (`run_id`, `claim_id`, `position`, `source_claim_id`): the claims a run worked, and for a copy the claim it was copied from. `cap`, `summary` and `todos` go.

**Starting one.** The dashboard calls the backend's `start_dispatch` (`POST /api/dispatches`, `{concurrency}`) or `start_evaluation` (`POST /api/evaluations`, `{concurrency, eval_set, tiny}`). The backend writes nothing and calls the service through `agent_service`; a 409 from the service becomes a 409 for the dashboard ("A dispatch or evaluation is already running"), and a service that can't be reached becomes a 503 ("The agent's service isn't running"). The service takes a non-blocking lock in the route, answers 202 at once or 409, then in a background task creates the run through the backend (`create_dispatch` or `create_evaluation`, with N, the set, the model and the effort), runs `dispatcher.dispatch`, and finishes it (`finish_run`), or marks it failed with the error if the dispatch itself broke. The lock is released in the task's `finally`. The service's lifespan calls `stop_runs` at startup, so a run cut off by a restart shows as stopped. The claim agent gets no tool for any of this.

**The summary**, on `get_run`, is built from the records with no model: the run's claims with their status, decision and payout; counts of approved, declined and referred; each payout waiting for a sign-off; each claim left for a handler (refused twice) and each still in progress; and the run's totals: model cost, tokens, agent time and wall time (first claim start to last finish, as the lab measures `seconds`).

### Evaluations and the answer key

- **Seeding** stores the held-out claims in `held_out_claims` (as JSON, like policies, out of the queue) and both sets' decisions in `handler_decisions` (`eval_set`, `claim_id`, `decision`, `payout`, `tiny`). Nothing in `backend/claims.py` reads either table; a structure check greps for that.
- **Copies.** `create_evaluation` copies the set's claims (from `claims` for the evaluation set, taking only the claim's own fields, so a decided claim copies fresh; from `held_out_claims` for the held-out set), each with a new id, `<claim>-<run hex>` such as `CLM-1001-3f9a2c1b`, in its `claim_id`, status waiting, and `evaluation_id` set to the run. The claims' text never mentions its own id (I checked), so the id is the only place it needs writing.
- **Kept apart.** `list_claims` (the queue and the dispatch's listing) leaves out claims with an `evaluation_id`, so the queue's counts never move and a dispatch never carries on a copy. `sign_off_claim` refuses a copy with a 409, and the claim page shows no sign-off form for one. `get_claim` on a copy returns the claim's own fields and `evaluation_id`, nothing from `handler_decisions`.
- **Stopped.** An evaluation cut off by a restart is marked stopped; its copies stay as they are and the scoreboard scores what it has, labelled stopped.

### The scoreboard

`backend/scoring.py` holds the lab's rules, with the brief's costs: a wrongful decline $1,500, a wrongful approval its payout (paid or not), a needless referral $50, a wrong amount on a right approval the difference. A copy with no decision counts as a referral with a payout of 0. Per evaluation: `decision_accuracy`, `accuracy` (decision matches and payout within a dollar), cost of mistakes, straight-through rate (share not referred), model cost per claim, time per claim (agent time), and the run's wall time. `list_evaluations` returns them newest first with the set, N, the model and the effort; `get_evaluation` adds each claim: the agent's decision, payout and reason beside the handler's, `right`, its mistake cost, its cost and time.

### Connections

- **Agent:** one `psycopg_pool.ConnectionPool` per process (`max_size=4`, a long `timeout` so a claim agent waits for a connection instead of failing). `PostgresSaver` holds a lock around every read and write, so each claim run gets its own saver on that pool, as the brief says; 25 agents sharing one saver would take turns.
- **Backend:** the engine stays at 4 with no overflow and gets a long `pool_timeout`, so 25 claim agents' requests queue for a connection instead of failing after 30 seconds.
- That's 4 for the backend and 4 for the agent's service, plus 4 for `uv run -m agent`: 12 at most.

### Langfuse

`tracing.config` adds `"langfuse_tags": [run_id]` to the metadata when the claim is worked in a run (the installed Langfuse callback reads it). Each claim keeps its session `<claim>/<thread>`.

### What goes

The queue agent and its middleware (`ModelRetryMiddleware`, `ToolErrorMiddleware`, `keep_going`), `run_queue`, `backend/instructions/queue.md`, the to-do list (`write_todos`, the `todos` table and its end-to-end test), `take_claim`, `create_run`, the cap and the model-written summary, and `uv run -m agent --cap`. Seeding on Supabase drops `todos` explicitly, since it leaves `metadata`. The queue page's "Run agent" on a single claim stays.

### Windows

No new processes: `npm run dev` still starts the same three with `uv run` and Vite. Nothing new uses POSIX-only calls.

## Phases

### Phase 1: Cost and time for every claim

Builds: the price table and `cost` beside the Groq model; `ClaimContext.run_id`; the `usage` and `work_times` tables with `record_usage`, `record_work` and `totals`; recording from the model node and from `work`; `langfuse_tags`. Everything still runs as today (the queue agent passes `run_id` for its claims), so the change is checked on its own before the dispatcher.

- [x] `harness.model()` is unchanged: Groq, `qwen/qwen3.8-27b` or `MODEL_NAME`, with no `reasoning_effort`
- [x] Unit test: `harness.cost` gives tokens × Groq's prices for the default model, worked out by hand in the test, and 0 for a model missing from `PRICES`
- [x] A stub-model test: each model call records its tokens, model and cost with the claim and its run; the stub's replies carry `usage_metadata` as Groq's do
- [x] A stub-model test: a claim that waits for a sign-off records two passes of work time, neither including the time between the interrupt and the resume (the test sleeps between them and checks the sum stays below the sleep)
- [x] A claim that fails records its work time and usage too
- [x] `tracing.config(..., run_id)` has `langfuse_tags == [run_id]` with a run, and no tags without one
- [x] `grep -rn "api.groq.com\|PRICES" agent backend` shows only `agent/harness.py` (and its tests)
- [x] `npm run check` is green with `.env` moved out of the way

### Phase 2: The dispatcher in place of the queue agent

Builds: `agent/dispatcher.py`; `harness.work_in_run`; rate-limit pass-through in `work`; one saver per claim run on a shared pool; the runs table reshaped with `create_dispatch`, `add_run_claim`, `finish_run`, `fail_run`, `stop_runs`, `get_run` and its summary; the service's `POST /dispatches` with its lock and the stop at startup; `uv run -m agent CLM-1001`. Removes the queue agent, the to-do list and `queue.md`.

**Found while building:** LangGraph 1.2.12 ran a node's `error_handler` but then raised the same error again when two or more tasks ran in a step, as any dispatch has (its background executor ignored the handled errors). A single task wasn't affected. 1.2.24 fixes it, sync and async, so `pyproject.toml` now requires `langgraph>=1.2.24`. The test of a claim still rate limited past its retries is the one that caught it.

- [x] Test with a stand-in for `work_in_run` (patched, as the lab's stand-in): at N=3 over 10 claims, never more than 3 are worked at once, and all 10 are worked
- [x] Test: the dispatch lists in-progress and waiting claims, oldest submitted first, and skips claims waiting for a sign-off. Skipping evaluation copies is checked in Phase 4, which makes them
- [x] Stub-model test: a claim whose model raises `ModelRateLimitError` once carries on from its last saved step on the same thread, with `failures` still 0 and one decision
- [x] Stub-model test: a claim that keeps raising `ModelRateLimitError` past its retries stays in progress with a step saying so, and the dispatch works the other claims and finishes
- [x] Stub-model test: a claim that fails with another error goes back to the queue and is worked once more in the same dispatch; failing twice leaves it for a handler
- [x] Test: a claim the process is already working (a resume after a sign-off) is skipped by `work_in_run`
- [x] Test: each claim run gets its own `PostgresSaver` on one cached pool (patched pool, as `test_checkpoints.py` does today); in memory the saver is shared
- [x] Service tests: `POST /dispatches` answers 202 and creates the dispatch through the backend; a second while one runs gets 409; startup marks a running run stopped
- [x] Backend test: `get_run`'s summary counts approved, declined and referred, and lists sign-offs waiting, claims left for a handler and claims in progress, built from records set up by hand
- [x] `uv run -m agent CLM-1001` works one claim after `recover()` (test of `main` with a stub); `--cap` is gone
- [x] `agent/tests/test_recover.py` still passes, and a new test shows `recover()` skips evaluation copies and claims this process is working
- [x] `grep -rn "create_agent\|write_todos\|todos\|queue.md\|keep_going\|run_queue" agent backend dashboard/src e2e` finds nothing
- [x] `grep -rn "harness\." agent/dispatcher.py` shows only `harness.work_in_run`, and `harness.PROVIDER_LIMITS`, the errors it lets through for the retry policy
- [x] `npm run check` is green with `.env` moved out of the way: the Python checks were green at Phase 2's commit; the end-to-end tests still called the queue's routes until the dashboard moved to dispatches, and the whole check is green from Phase 3

### Phase 3: Starting a dispatch from the dashboard

Builds: the backend's `start_dispatch` through `agent_service.start_dispatch`, with 409 and 503; `get_latest_dispatch`; the run panel with N, its claims, cost and time and the summary; the instructions page with the claim's instructions only; the stand-in recording bodies; the end-to-end test.

- [x] Backend tests: `start_dispatch` passes N to the service; a 409 from the service is a 409; a service that can't be reached is a 503 with "The agent's service isn't running"; nothing is written before the call
- [x] Vitest: N starts at 3 and accepts 1 to 25 only; Start is disabled while a dispatch runs; a refusal and an unreachable service show their message; the panel lists the dispatch's claims with their status and shows its cost and time; a finished dispatch shows its summary
- [x] End-to-end (`e2e/runs.spec.ts`): setting N to 7 and pressing Start reaches the stand-in as `/dispatches` with `{"concurrency": 7}`
- [x] End-to-end: a dispatch played out through the API (`create_dispatch`, `add_run_claim`, decisions, `finish_run`) shows its claims and summary in the panel
- [x] `grep -rn "fetch(" dashboard/src --include=*.tsx` finds nothing (every call through `api.ts`)
- [x] `npm run check` is green with `.env` moved out of the way

### Phase 4: Evaluations

Builds: seeding the answer key and the held-out claims; `create_evaluation` making copies; copies kept out of the queue and the dispatch; sign-off refused on a copy; the service's `POST /evaluations`; the dispatcher on an evaluation's copies; held copies cleared.

- [x] Seed test: `held_out_claims` has 25 rows and `handler_decisions` 50 (25 a set, 5 of each `tiny`); the queue still lists 25 claims
- [x] Test: an evaluation of the evaluation set, `tiny`, creates 5 copies with new ids in their records and `evaluation_id`; the queue's claims and counts are the same before and after the evaluation runs on stub models
- [x] Stub-model test: a copy approved over the limit counts as finished, its saved progress is cleared (`get_tuple` returns nothing) and it's never paid
- [x] Test: `get_claim` on a copy has no field from `handler_decisions` (no handler id, no `decided_on`, nothing but the claim's own fields and `evaluation_id`)
- [x] Test: `sign_off_claim` on a copy is refused with a 409
- [x] Test: a dispatch after an evaluation stopped partway lists no copies, and `recover()` leaves them alone (this also closes Phase 2's check that a dispatch skips copies)
- [x] Service test: `POST /evaluations` passes the set and N; a second start, dispatch or evaluation, is refused while one runs
- [x] `grep -rln "handler_decisions\|held_out_claims" backend agent` (outside the tests) shows only `backend/tables.py`, `backend/seed.py` and `backend/evaluations.py`. The set's name, `"held_out"`, also appears as an allowed value in `backend/models.py` and `agent/service.py`
- [x] `npm run check` is green with `.env` moved out of the way

### Phase 5: The scoreboard

Builds: `backend/scoring.py`; `list_evaluations` and `get_evaluation`; the Scoreboard and evaluation pages; the claim page without a sign-off form on a copy; the end-to-end tests.

- [x] Scoring tests on a hand-built set of five answers (a right approval, a wrong amount, a wrongful decline, a wrongful approval, a needless referral, and an undecided claim counted as a referral), with each measure worked out by hand in the test
- [x] Backend test: `list_evaluations` is newest first with set, N, model, effort, status and every measure; `get_evaluation` has each claim's handler and agent answers, `right`, its mistake cost, cost and time
- [x] Vitest: the Scoreboard lists evaluations with every measure and a stopped one as stopped; the evaluation page marks misses and links each claim to `#/claims/<copy id>`; a copy's claim page has no sign-off form
- [x] End-to-end: choosing the held-out set, tiny, N=5 and pressing Start reaches the stand-in as `/evaluations` with those values
- [x] End-to-end: an evaluation played out through the API (`create_evaluation`, decisions on its copies, `finish_run`) shows on the Scoreboard with its measures and opens to its claims
- [x] `npm run check` is green with `.env` moved out of the way

### Phase 6: The live runs and the documents

After one `npm run seed`, with `npm run dev` and the default model on Groq, checked through the Playwright and Supabase MCP servers.

**Checked on 2026-11-28:** Groq answers with `x-ratelimit-limit-tokens: 8000`, the free tier (the Developer plan allows 250,000 a minute). One claim's model call sends several thousand tokens, so at N=25 nearly every call would be rate limited, and the day's 200,000 tokens would run out in the first dispatch. The live runs below are on hold until the student chooses a paid tier or smaller runs. The Playwright and Supabase MCP servers aren't connected in this session either.

On Groq's free tier these runs won't fit in one day's tokens (see "Before we start"). Before starting, I'll check which tier is in use. On a paid tier, the runs go as below. On the free tier, I'll stop and agree smaller runs with you first, such as the dispatch's kill and carry-on at N=3 over five claims, and the `tiny` evaluations only. I'll write down which criteria couldn't be checked, rather than tick them.

- [ ] A dispatch at N=3, stopped partway with `kill -9 $(lsof -ti tcp:8002)` (the reloader and its worker), which stops `npm run dev`; then `npm run dev` again
- [ ] A dispatch at N=25 carries on the claims left in progress as the same attempts (same thread, same `failures`) and works the rest with 25 at once, which the `work_times` start times show
- [ ] Its wall time is well under the sum of its claims' times; claims worked from the start take about as long as at N=3, or I report where the time goes (model, backend or connection waits), keeping to 4 connections
- [ ] Claims held for sign-off wait, and a sign-off on the dashboard pays within five seconds
- [ ] No claim fails for want of a database connection, and during the dispatch `pg_stat_activity` shows no more than 12 connections whose user is postgres
- [ ] An evaluation of the evaluation set at N=25, and one of the held-out set's five `tiny` claims at N=5, show on the Scoreboard with every measure; the queue page's counts are the same before and after them
- [ ] Through Langfuse's API, the N=25 dispatch's claims are found together by its tag
- [x] `docs/SPEC.md` (its sections on running the queue and what the team needs to see; Rules untouched), `docs/TECH_STACK.md`, `docs/PROCESS.md` (these runs replace the five-claim cap), `docs/CODE_STANDARDS.md` (the agent's five parts, and the LangChain rule) and `docs/STATUS.md` describe the product as it now is. `docs/SPEC.md` gained a section, "Checking the agent's work", for the evaluations; its Rules are unchanged. The live results go in once the runs are done
- [ ] `npm run check` is green with `.env` moved out of the way

### Phase 7: Review before handover

Review the whole build's diff (`git diff <Phase 1's commit>^`) against `docs/CODE_STANDARDS.md`, as the PR's reviewer would, looking at least for:

- the same thing done in two places or two ways (backend calls, URLs, settings, the model's settings, how a run is started)
- a module holding more than one concern or reaching into another (the dispatcher touching anything in the harness but `work_in_run`; claim rules in the harness)
- hand-written machinery where LangGraph has a built-in (retries, concurrency, error handling, routing a retry)
- text from another service being matched
- dead code from the queue agent, and parameters only tests use

Each finding and its fix goes here, under "Review before handover", then `npm run check` and the results.

- [x] Every finding fixed and written down below
- [x] `npm run check` is green with `.env` moved out of the way

## Review before handover

Reviewed on 2026-11-28: the whole diff from Phase 1's commit (`git diff 2680f18^`), against `docs/CODE_STANDARDS.md`. Backend URLs and HTTP calls are only in `agent/api.py` and `backend/agent_service.py`, Groq's URL only in `agent/harness.py`, and every dashboard call goes through `dashboard/src/api.ts`. The dispatcher uses LangGraph's own `Send`, `Command`, `RetryPolicy(retry_on=...)`, `error_handler` and `max_concurrency`, with no loops of ours.

Findings and fixes:

1. **Dead field.** `Totals.first_started_at` was computed and sent but nothing read it. Removed from the backend, the dashboard's types and the fixtures.
2. **The same thing done in two places.** The queue page and the Scoreboard each turned a refused start into a message. `api.start` in `dashboard/src/api.ts` now returns the refusal, or "The start didn't go through" when the reply isn't the backend's, and both pages use it. A test covers the second case.
3. **A copy could still be worked outside its evaluation.** The backend refused a sign-off on a copy, but `run_agent` would work one with no run, so its cost wouldn't count in the evaluation. Only the dashboard hid the button. `require_not_a_copy` in `backend/claims.py` now guards both, with a test.
4. **A stale docstring.** `agent/claims.py` said it held only the rules for after a worker finishes; it now also chooses what a run works. Reworded.
5. **Kept, with a reason: 25 at once in two services.** `MAX_CONCURRENCY` is in `backend/models.py` and in `agent/service.py`, and the dashboard has `MAX_AGENTS`. Each service checks its own input, and the agent never imports the backend, so the limit is stated at each boundary.
6. **Kept, with a reason: the dispatcher uses `harness.PROVIDER_LIMITS` as well as `harness.work_in_run`.** They're the errors that function lets through for the retry, so they're part of its contract, not a second way into the claim agent.
7. **Noted: a claim run on its own** (`uv run -m agent CLM-1001`, or Run agent) that's still rate limited after its retries now stays in progress for the next dispatch, as the brief says, instead of failing. On the command line that ends with the error printed.

`npm run check` with `.env` moved out of the way: green. 167 Python tests (99.6% coverage), ruff and pyright clean; 29 dashboard tests, ESLint, Prettier and tsc clean; 9 end-to-end tests.

## Live runs

On hold, as Phase 6 says: Groq is on its free tier (8,000 tokens a minute), and the Playwright and Supabase MCP servers aren't connected in this session.

## Decisions (closed)

Reviewed by the student on 2026-11-28. The plan above follows each one.

1. **The model stays on Groq**, `qwen/qwen3.8-27b` or `MODEL_NAME`, not GPT-6 Luna on OpenRouter. Cost is worked out from Groq's token counts and its prices in `PRICES`, and the reasoning effort is recorded as `"none"`.
2. **A failed claim is tried once more by LangGraph, with a `Send`.** The worker node returns `Command(goto=Send("work_claim", ...))` for a claim back in the queue after its first failure, with no loop of ours. LangGraph runs it in the next step, so it goes after the claims already being worked.
3. **`recover()` stays as we built it.** `run_claim` calls it first, as now, and it shares `carry_on` with the dispatcher's `work_in_run`. The dispatcher doesn't call it, since its own listing carries on every claim in progress.
4. **One `runs` table for dispatches and evaluations**, with `kind`. It's the simpler choice: cost, time, `run_claims`, the Langfuse tag, the one-run-at-a-time rule and "mark running runs stopped" all point at one `run_id` and one status, with nothing done twice. Two tables would mean two versions of each of those. The evaluation-only columns (`eval_set`, `tiny`) are the only cost: two columns that are null for a dispatch.
5. **Copy ids are `<claim>-<run hex>`**, such as `CLM-1001-3f9a2c1b`.
6. **Run time is first claim start to last finish**, as the lab measures it, so a stopped evaluation still has a meaningful time.
