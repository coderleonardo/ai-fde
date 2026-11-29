# Plan: fixing the harness review

The review in `docs/HUMAN_REVIEW_HARNESS.md` found that the agent's code isn't fit for a PR: backend calls scattered through the code, no module structure, the harness tangled with claim rules, hand-rolled plumbing where LangChain has a built-in way, and instructions written as scripts. This plan confirms each finding, explains how it got through, fixes the agent, cleans up the backend, retests, and changes `docs/PROCESS.md`, `docs/CODE_STANDARDS.md` and `docs/STATUS.md` so it doesn't happen again.

Nothing in the product's behavior changes: the same API (less one dead operation), the same rules, the same dashboard. This is a refactor plus new instructions.

## The findings, confirmed

The review was written against a build with `main.py`, `queue.py` and `tools.py`. Ours has the whole agent in one file, `agent/main.py` (304 lines). Following the review's intent, here is what applies to our code.

1. **Backend calls and URLs.** Ours has one base URL and one `call()` helper, so it doesn't have two ways to call the backend. But:
   - the base URL `http://localhost:8000` is hard-coded (`agent/main.py:25`), so the agent can't reach a backend anywhere else
   - 18 `/api/...` path strings are spread across tools, the worker and the runner
   - `call()` returns raw text, so every caller parses JSON itself and checks `reply.startswith("Refused")`. Errors are strings that are easy to miss.
2. **Module structure.** There are no modules. One file holds the HTTP client, the model, the middleware, both sets of tools, the worker, the runner and the claim rules. The backend reaches into it with `from agent import main as agent` (`backend/main.py:15`), and the tests reach in to patch `main.backend`.
3. **Harness mixed with business logic, and hand-rolled state.**
   - The tools are built inside `claim_tools(claim_id)` and `queue_tools(run_id, worker_model)` so that closures can capture the ids. LangChain 1.x passes that state itself: `create_agent(..., context_schema=...)`, with tools that take `runtime: ToolRuntime[...]`. I checked it in a spike against our installed LangChain 1.4.2: the `runtime` argument stays out of the tool's schema, so the model never sees or sets the claim id.
   - `run_queue` is a hand-written loop that invokes the agent, polls the run, appends a nudge and invokes again, all inside a `try`. A middleware hook (`after_model` with `jump_to`) does the same in a few lines. I spiked that too.
   - Claim rules sit in the harness. `outcome()` matches the backend's string `"Not decided by the agent"`, and `work()` pays an approval the worker forgot to pay.
   - `worker_model` and `no_model` exist only so tests can inject models.
4. **Instructions as scripts.** `queue.md` is 7 numbered steps. `claim.md` is a 6-step procedure, a fixed reading list, and a copy of the payout method and the decision rules. Both are already in the manual (sections 2, 4 and 6), and the agent can look them up.

**The backend and the dashboard.** The dashboard is clean: every call goes through `dashboard/src/api.ts`, the backend address comes from `UNDERCOVER_API` in `vite.config.ts`, and e2e uses relative paths. The backend has the same kind of problems on a smaller scale:
- `backend/main.py` is 508 lines with every route in it
- `take_claim` calls the `start_claim` route handler as a function
- `end_run` builds SQL from a column name and works out the status from that name
- `GET /api/policy-wording` is dead: nothing has called it since the harness replaced it with section lookups

## How this got through

Every automated check passed, and that was the problem. Nothing in our process looks at design.

- **The plan chose the closures.** `docs/PLAN_HARNESS.md` says "Worker tools are bound to their claim ... in a closure". Neither of us checked whether LangChain already had a way to do it. `docs/PROCESS.md` never asks the plan to look for the framework's built-in way first.
- **The plan asked for a script.** The plan said the claim instructions "follow the manual's section 4", and they did, step by step. Nothing in the standards says instructions should set a goal rather than a procedure.
- **The code only ever grew.** Each phase added to `agent/main.py`. The process has no step where someone reads the whole change as a reviewer would, and no point at which code gets reorganized.
- **The standards are six lines**, about simplicity and comments. They say nothing about modules, where backend calls live, configuration, or keeping the harness apart from the business logic. "Keep it simple" was read as "keep it in one file".
- **Green checks were treated as done.** Ruff, pyright, 80% coverage and passing tests all measure correctness, not structure, so the handover said "done" on a structure nobody had reviewed.

## Approach

**The agent becomes four modules, each with one job:**

| Module | What it holds | What it doesn't |
|---|---|---|
| `agent/api.py` | Every call to the backend, one function per operation (`get_claim`, `take_claim`, `finish_run`, ...), and the base URL in one place, from `UNDERCOVER_API` (default `http://127.0.0.1:8000`, the same variable the dashboard uses). A refused request raises `Refused`, with the status and the backend's reason. | Prompts, models, tools |
| `agent/tools.py` | All the tools for both agents, with their two contexts: `ClaimContext(claim_id)` and `RunContext(run_id, work_claim)`. Each tool takes `runtime: ToolRuntime[...]` and calls `api`. | HTTP, paths, error handling |
| `agent/claims.py` | UnderCover's rules that the harness relies on: `settle(claim_id, error)`, which leaves a claim safe after a worker (releases it if it's undecided, pays an approval the worker forgot to pay) and returns its one-line outcome | Anything about agents |
| `agent/harness.py` | The agent machinery: `model()`, the middleware, the worker, and the two entry points `run_claim(claim_id, thread_id)` and `run_queue(run_id, thread_id)` | Claim rules, decisions, payouts |

`agent/main.py` goes. The backend imports only the two entry points: `from agent.harness import run_claim, run_queue`.

**Refusals are handled once, by middleware.** A tool calls `api.pay_claim(...)`. If the backend refuses, `Refused` is raised and LangChain's `ToolErrorMiddleware` turns it into the tool message `Refused (409): ...` for the model. No tool checks a string. Any other exception still fails the claim, as now.

**The runner keeps itself going with a hook, not a loop.** An `after_model` middleware: if the runner wants to stop while the run is still running, it adds the nudge and jumps back to the model, up to twice. `run_queue` becomes: build the runner, invoke it once, and mark the run failed if it didn't finish or if it crashed.

**Which claim was left for a handler comes from the backend's state, not a matching string.** After a release, a claim that is `decided` was left for a handler, and a claim that is `waiting` is back in the queue. The agent no longer knows the text `"Not decided by the agent"`.

**Tests inject models by patching `harness.model`, not through parameters.** A fixture in `agent/tests/conftest.py` makes `harness.model` return stub models in the order the agents are built (the runner first, then each worker). It also points `api` at the in-process backend. Production signatures become exactly what `docs/TECH_STACK.md` says: `run_queue(run_id, thread_id)` and `run_claim(claim_id, thread_id)`. `worker_model` and `no_model` go.

**The instructions give a goal, the rules that bind it, and where to find things.** They stop scripting the steps and stop copying the manual.
- `claim.md`: you decide one claim the way a careful UnderCover handler would. A good decision rests on the wording first and the manual where the wording is silent, on sections you actually read, never on memory. The manual explains how handlers work a claim (section 4), the three decisions (section 2), the documents (section 5) and the payout (section 6). It also says what the decision must contain, what the system enforces (sign-off over $1,000), and that turns are limited, so independent lookups go together.
- `queue.md`: work the waiting claims within the cap, simplest first, so every claim you take ends decided or left for a handler. Keep the to-do list true to what you're doing. Finish with a summary for the handlers. It also says what the backend enforces (the cap, retries, missed claims) and what the summary must say.
- Each comes out at about a third of its current length. The live trial checks that the agent still reads what it needs.

**The backend gets FastAPI routers.**
- `backend/main.py`: the app, the startup, and the routers
- `backend/db.py`: also the per-request connection (`get_db`, `Db`) and the small read helpers
- `backend/records.py`: policies, customers, handlers, documents and their sections, instructions
- `backend/claims.py`: a claim's lifecycle, its steps and reads, and `run_agent`
- `backend/runs.py`: runs and their to-do lists

`take_claim` and `start_claim` share a plain `start()` function, and `end_run` becomes `finish()` and `fail()` with plain SQL. `GET /api/policy-wording` and its test go. Every other route keeps its path, `operation_id` and response, so the dashboard and e2e don't change.

## Phases

### Phase 1: `agent/api.py`

Add `api.py` with one function per backend operation the agent uses, `Refused`, and the base URL from `UNDERCOVER_API`. Switch `agent/main.py` over to it, so `call()` and every path string leave `main.py`. Add `agent/tests/conftest.py` to point `api` at the in-process backend for every agent test.

- [x] `uv run pytest agent/tests/test_api.py` passes: a call returns parsed JSON; a refused call raises `Refused` with the status and the backend's reason; the base URL comes from `UNDERCOVER_API`, and the default is `http://127.0.0.1:8000`
- [x] `grep -rn '"/api\|/api/' agent --include=*.py | grep -v tests` finds paths only in `agent/api.py`
- [x] `grep -rn "httpx\|localhost\|127.0.0.1" agent --include=*.py | grep -v tests` finds them only in `agent/api.py`
- [x] `grep -n 'startswith("Refused")' agent/*.py` finds nothing
- [x] `npm run check:python` passes, with coverage of 80% or more
- [x] Added during the build: a refusal is now raised, so the refusal handling moved into this phase. LangChain has a built-in for it, `ToolErrorMiddleware(on_error)`, which turns the exceptions you choose into the tool's reply and lets the rest raise, so we use that instead of writing our own `wrap_tool_call`

### Phase 2: `agent/tools.py` and `agent/claims.py`

Move every tool into `tools.py`, with `ClaimContext` and `RunContext` and `runtime: ToolRuntime[...]` in place of the closures. Add the `Refused` middleware. Move `outcome` and the forgotten-payment rule into `claims.settle`, with "left for a handler" read from the claim's status. For now `agent/main.py` builds the agents with `context_schema` and `context=`.

- [x] A test lists the worker's tools and the runner's tools from `tools.py`: the same names as now, with no `claim_id` or `run_id` in any tool's schema except where the model chooses the claim (`work_claim`)
- [x] A test runs a worker with `context=ClaimContext("CLM-1002")`, and its `get_claim` reads CLM-1002
- [x] A test confirms a refused `pay_claim` reaches the model as `Refused (409): ...` and the run goes on
- [x] `grep -n "def claim_tools\|def queue_tools\|Not decided by the agent" agent/*.py` finds nothing
- [x] All the existing behavior tests pass, moved over unchanged in what they assert: the full run with reads, the call limit, a failure and a retry, two failures left for a handler, the cap, the missed-claim check, the crashed runner
- [x] `npm run check:python` passes

### Phase 3: `agent/harness.py`

Move `model()`, the middleware, the worker and the two entry points into `harness.py`. Replace the nudge loop with the `after_model` hook. Drop the `llm` and `worker_model` parameters and inject stub models through the conftest fixture. Delete `agent/main.py`. Point `backend` and `e2e/server.py` at `agent.harness`.

- [x] `agent/main.py` doesn't exist, and `grep -rn "agent.main\|agent import main" --include=*.py .` finds nothing
- [x] `run_queue` and `run_claim` take exactly `(run_id, thread_id)` and `(claim_id, thread_id)`
- [x] `run_queue` has no loop: `grep -n "for \|while " agent/harness.py` finds only the step-recording loop in the worker, the nudge counter and text in strings: `run_queue` invokes the runner once
- [x] A test with a runner that stops early sees two nudges, then the run marked failed with "The runner stopped without finishing the run"
- [x] `grep -n "approve\|payout\|decision" agent/harness.py` finds only the harness's own failure message, "The worker finished without recording a decision": the claim rules live in `claims.py`
- [x] The backend's tests patch `backend.runs.run_queue` and `backend.claims.run_claim` (renamed in phase 5; in this phase still `backend.main`), not the agent's module
- [x] `npm run check:python` passes
- [x] Added during the build: a test that a runner which finishes on its own is never nudged

### Phase 4: Instructions with a goal

Rewrite `backend/instructions/claim.md` and `backend/instructions/queue.md` as above.

- [x] Neither file has a numbered list of steps: `grep -nE "^[0-9]+\. " backend/instructions/*.md` finds nothing
- [x] `claim.md` doesn't copy the payout method or the decision definitions. It points to the manual's sections 2, 4, 5 and 6 and the wording's section 10 instead
- [x] Both keep the rules the system enforces and what the decision and the summary must contain: the sign-off over $1,000, the record's fields, the cap, retries, missed claims and the summary's contents
- [x] Each file is at most half its current word count (`wc -w`: claim.md now 839, queue.md now 306)
- [x] `grep -rn "evals" backend/instructions/` finds nothing
- [x] The instructions page shows both in the browser (checked by the e2e test "the agent instructions are shown read only")
- [x] `npm run check:python` passes
  - Result: claim.md is 316 words (from 839) and queue.md is 153 (from 306)

### Phase 5: The backend, in routers

Split `backend/main.py` into `records.py`, `claims.py` and `runs.py` routers. Move `get_db`, `Db` and the read helpers into `db.py`. Share `start()` between `start_claim` and `take_claim`. Replace `end_run` with `finish()` and `fail()`. Remove `GET /api/policy-wording`.

- [x] `backend/main.py` holds only the app, the startup and `include_router`, under 30 lines (28)
- [x] No route handler calls another route handler, and `grep -n "noqa: S608" backend/*.py` finds only the fixed table and column names in `db.py` (the seed and `record`)
- [x] A test confirms the list of `operation_id`s in `app.openapi()` is the same as before, less `get_policy_wording`
- [x] `curl localhost:8000/api/policy-wording` is a 404, and every other route answers as before
- [x] `npm run check` passes in full: the dashboard and e2e tests pass unchanged
- [x] Added during the build: the `Text` model went with `GET /api/policy-wording`, its only user

### Phase 6: Standards, process, retest and handover

Update `docs/CODE_STANDARDS.md`, `docs/PROCESS.md`, `docs/STATUS.md` and `docs/TECH_STACK.md` (below). Review the whole diff of this build against the new standards, as the reviewer would, and fix what it finds. Retest in full, then run a live trial.

- [x] `docs/CODE_STANDARDS.md` has the new rules on structure, configuration, the harness, using the framework's own features, and instructions
- [x] `docs/PROCESS.md` has the new steps: check the framework's built-in way when planning, review the diff before each commit, and a review phase before handover
- [x] `docs/STATUS.md` describes the new layout and records this review: what it found and what changed. `docs/TECH_STACK.md` names `agent.harness` and `UNDERCOVER_API`
- [x] The review of the whole diff is written up in this plan, under "Review before handover", with each finding and its fix
- [x] `npm run check` passes in full
- [x] Live trial, by hand: stop the backend, delete `backend/undercover.db`, start `npm run dev`, and start a run capped at 5 on the default model. Five claims are worked on their own, the to-do list fills in and is ticked off, each claim's reads show the sections its decision rests on, the summary appears, and the other 20 claims stay `waiting`. The results are compared with the trial on 2026-11-11 (5 claims, no failures, 6 to 8 sections read each)
  - Result on 2026-11-12, RUN-82743fff: five claims worked in about 25 minutes, with no failures and no nudges. The runner took the five smallest claims:
    - CLM-1023, approved for $61.00 (5 sections read)
    - CLM-1025, approved for $71.00 (6 sections read)
    - CLM-1013, declined (11 sections read)
    - CLM-1004, approved for $136.00 (8 sections read)
    - CLM-1019, referred (8 sections read)

    That is $268.00 paid, and 7.6 sections read on average, against 6 to 8 on 2026-11-11. The to-do list was ticked off, with CLM-1019 marked "Left for a handler", and the summary appeared. The other 20 claims stayed `waiting`.
  - CLM-1023, CLM-1025 and CLM-1013 got the same decisions as on 2026-11-11.
  - CLM-1004 (Baggage Delay, $186 claimed) was declined on 2026-11-11, with reasons that argued it was covered. This time it was approved, but the $50 deductible was taken off. The manual's section 6 applies the deductible only to Baggage and Personal Effects and to Emergency Medical, so by that reading the payout should be $186.00. The worker had read section 6. This is noted as a known limit, for the student to decide on, rather than tuned in this build.
  - The summary called CLM-1019 a claim "left for a handler's sign-off". It is a referral, not a sign-off.
  - The database from 2026-11-11 was kept in the session scratchpad rather than deleted.

## Review before handover

The whole diff of this build (`git diff c3a1327`), read against the new `docs/CODE_STANDARDS.md`.

**Fixed:**
- `agent/tests/test_queue.py` imported `backend.main as backend` only to get the app, unlike every other test. It now imports `app`.
- Phase 1 wrote its own `wrap_tool_call` for refusals. LangChain's `ToolErrorMiddleware` does exactly this, so the build uses it.
- Two tests had assertions that couldn't fail: one compared a set with itself, the other ended in `or True`. Both were rewritten before they were committed.
- `api.client()` read the environment inline, so the test for it had to undo the fixture. `api.base_url()` is now tested directly.

**Kept, with the reason:**
- `thread_id` is passed in the config, but there is no checkpointer yet, so it has no effect. `docs/TECH_STACK.md` sets the entry points' signatures, and durable state is a later build.
- The runner looks up its run with `get_latest_run`, not by its id. The backend allows only one running run, so it is always the same run. Adding `GET /api/runs/{run_id}` would change the API, which this build promised not to do.
- `backend/db.py` raises `HTTPException` from `record`. It is the request-side read helper and the FastAPI dependency `Db`, and splitting it out would add a module for three functions.
- The step "The worker approved without paying, so the harness paid the payout" keeps its wording: the dashboard and the tests already show it, and the harness is what calls `claims.settle`.
- `docs/notes/` still mentions `agent/main.py`. Those are the student's own untracked course notes, not the product's documents, so I left them as they are.

## Changes to the documents

**`docs/CODE_STANDARDS.md`** gets these new rules:
- **Structure.** One module per concern, named for it. A module uses another only through its public functions: no reaching in, no circular imports. Split a file when it holds two concerns, not when it gets long.
- **External services.** Each service, such as the backend or a model provider, is called from one module, with its base URL in one place and from the environment. Errors are exceptions, not strings to check.
- **The agent.** The harness (agents, middleware, the run loop) is separate from the business rules and from the tools. Tools sit together in one module. Use the framework's own features before writing your own: `context_schema` and `ToolRuntime` for state, middleware for retries, limits, error handling and keeping an agent going. Production code has no parameters that only tests use.
- **The backend.** Routes go in FastAPI routers, one per resource. A route never calls another route. No SQL built from strings, except fixed table names.
- **Instructions.** An agent's instructions give it a goal, the rules that bind it, and where to find what it needs. No numbered procedures, and no copies of documents the agent can read.
- **Reviewable.** Code is done when a reviewer would pass the diff, not when the checks are green.

**`docs/PROCESS.md`** gets these changes:
- *Planning:* for each design choice, check whether the framework already does it (the docs MCP servers, such as LangChain's), and say in the plan which built-in you're using or why you aren't. Plan the module layout before the phases.
- *Implementing:* a new step 2, review the phase's diff against `docs/CODE_STANDARDS.md` before checking the criteria. The last phase of every plan is a review of the whole build's diff, written into the plan, before handover.
- *Rules:* green checks are necessary, not sufficient. When a phase makes a file hold a second concern, split it in that phase.

**`docs/STATUS.md`** gets:
- the new module layout
- a short "Reviews" section recording this review and what changed, so the next build starts from it

## Decisions

For the student to review.

1. **`agent/api.py` returns plain dicts, not the backend's Pydantic models.** The agent reaches the backend only through its API, as `docs/TECH_STACK.md` says, so importing `backend.models` would tie the two together. The tools pass the JSON on to the model as it comes.
2. **The forgotten-payment rule stays, in `claims.py`.** It is a business safety net: an approval of $1,000 or less shouldn't be left unpaid because the model forgot a step. It is UnderCover's rule, not the harness's, so it moves out of the harness.
3. **`RunContext` carries `work_claim`, the function that runs a worker.** `tools.py` can't import `harness.py`, since the harness imports the tools. Passing the function in the context keeps the dependency one way, and it is the context's job to carry what a tool needs for this run.
4. **`UNDERCOVER_API` for the agent's backend URL**, the same name the dashboard's Vite proxy already reads, so the product has one setting for where the backend lives.
5. **Shorter instructions are a risk to the agent's accuracy**, because the fixed reading list helped the small model read the right sections. The live trial in phase 6 checks this against the last trial. If the agent reads clearly less, or fails more, I'll stop and show you before tuning the instructions.
6. **No change to behavior or the API**, except removing the dead `GET /api/policy-wording`.
