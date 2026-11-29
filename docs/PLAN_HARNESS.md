# Plan: the agent's harness

The harness turns the pilot's single-claim agent into one that runs the whole queue by itself. A queue runner plans the run as a to-do list, hands each claim to a fresh claim worker, looks up only the sections of the manual and the wording it needs, survives failures, and finishes with a summary for the handlers.

Built from `docs/HARNESS.md`, within `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md` and `docs/BRAND.md`. `docs/PLAN.md` is the pilot's finished plan and stays as it is.

## Approach

**Two agents, both LangChain's `create_agent`, no new framework.** The *queue runner* is the agent the handlers start. Its tools let it see the waiting claims, write its to-do list, hand a claim to a worker and finish the run. The *claim worker* is a new `create_agent` built for each claim, with a fresh thread and only that claim's tools. The worker's whole conversation stays inside `work_claim`. The runner gets back one line, so its context grows by one line per claim, not by every document the worker read. That is what "a fresh helper for each claim" and "each step stops getting more expensive" ask for. LangChain already has a `TodoListMiddleware` and the `deepagents` package has subagents. Both keep their state inside the agent, though, and the dashboard needs that state in the backend. So we write two small tools of our own instead.

**The backend keeps enforcing the rules.** As in the pilot, every rule that must hold "even if the agent tries" lives in the API:

- the cap on a run
- no claim decided or paid twice
- two failures and a claim is left for a handler
- a run can't finish while it has missed a waiting claim within its cap

The prompts ask the agent to behave. The API makes sure it does.

**Worker tools are bound to their claim.** Each worker's tools are built for one claim id, in a closure, so they don't take a `claim_id` argument. A worker can't read or decide a different claim by mistake, and it can't see the queue.

**The manual and the wording are looked up, not handed over.** The backend seeds `data/claims_manual.md` next to the wording and splits both into their numbered `##` sections. The worker has two tools: `list_sections(document)` returns the section titles, and `read_section(document, number)` returns one section. Each read goes through a claim-scoped API call, `POST /api/claims/{id}/reads`, so the backend records it. The claim page then shows exactly what the agent read. The record comes from the API, not from the model saying what it read. The worker loses `get_policy_wording`, the tool that returned the whole document.

**Failures are put right by code, at three levels:**

1. *Inside a call:* `ChatOpenAI(timeout=120, max_retries=5)` as now, plus LangChain's `ModelRetryMiddleware` on both agents to retry provider errors with backoff. A `ModelCallLimitMiddleware` on the worker stops a claim that loops (more than 12 model calls), so it fails instead of burning tokens. The claim instructions ask the worker to make independent tool calls together in one turn, such as reading the claim, the policy and the customer at once, or several sections at once, so a normal claim fits well within 12.
2. *Per claim:* `work_claim` catches any exception from the worker, records it as a step and calls `release_claim` with the error. The backend counts the failures. After the first, the claim goes back to `waiting`. After the second, it is left for a handler. `work_claim` returns that outcome to the runner as its one line, and the run carries on.
3. *Per run:* `finish_run` is refused while a waiting claim that is still within the cap hasn't been tried twice. The refusal names the missed claims, so the runner goes back for them. If the runner itself crashes, the run is marked `failed` with the error, and the claims stay safe, because each worker has already released its own claim.

**"Left for a handler" keeps the four states.** A claim that fails twice gets the decision `refer`, a payout of 0, the reason "The agent could not decide this claim after two tries (last error: …). A handler needs to decide it.", and the section "Not decided by the agent". Its status goes to `decided`. That matches how the pilot treats a referral: the agent's last word, which handlers pick up. The spec's four states stay as they are.

**No claim decided or paid twice.** `record_decision` already needs the claim `in_progress`. We add a check that the claim has no decision yet. An approval of $1,000 or less stays `in_progress` until it's paid, so without this check a worker could record a second decision. `pay_claim` already refuses a second payment, and `start_claim` only takes a waiting claim. Because failure counting happens in `release_claim`, the claim moves back to waiting and gets its count in a single database write.

**Runs and to-dos live in the backend.** A `runs` table holds the run id, the cap, the status (`running`, `finished`, `failed`), the summary and when it started and ended. A `todos` table holds the run's items in order, each with its text, an optional claim id and a status of `todo`, `in_progress`, `done` or `handler`. `write_todos` replaces the whole list each time, the same pattern as LangChain's `TodoListMiddleware`. The model sends the list it means to keep, so there is no item-by-item bookkeeping. The cap is counted by the backend: `work_claim` registers each claim with the run, and the backend refuses a new claim once the run has started `cap` distinct claims. Retrying a claim the run has already started is allowed.

**Two ways to start, both through the backend.**

- `POST /api/runs` with `{cap}` starts the queue runner in a background task. It returns 409 if a run is already running.
- `POST /api/claims/{id}/run` starts a worker on one named claim, as in the pilot.

The cap is required in the request, because the API takes no optional inputs. The dashboard fills it in with the number of waiting claims.

**Two sets of instructions, both served by the backend.** `backend/instructions/queue.md` is for running the queue: plan the to-do list, choose an order, hand each claim over, retry what failed once, check for missed claims, write the summary. `backend/instructions/claim.md` is for working a claim. It replaces `backend/instructions.md` and follows the manual's section 4, "Working a claim": which sections to look up for which benefit, the repeat-claims rule, meals without receipts, and the payout. Both are written from the policy wording and the manual alone, never from `data/evals/`. `GET /api/agent/instructions` returns both, and the instructions page shows both.

**The model stays as `docs/HARNESS.md` item 6 describes:** `qwen/qwen3.8-27b` on Groq through `ChatOpenAI`, unless `MODEL_NAME` is set. The pilot's `model()` already does this, so nothing changes.

## API changes

Every operation has an `operation_id`, a one-line docstring and no optional inputs.

| Method and path | operation_id | What it does |
|---|---|---|
| `GET /api/documents/{document}/sections` | `list_sections` | The numbered sections of `wording` or `manual`: number and title |
| `POST /api/claims/{claim_id}/reads` | `read_section` | `{document, number}`; returns the section's text and records the read on the claim |
| `GET /api/claims/{claim_id}/reads` | `list_reads` | The sections read on a claim, in order |
| `POST /api/claims/{claim_id}/release` | `release_claim` | Now `{error}`; returns the claim to the queue, or after a second failure leaves it for a handler |
| `POST /api/runs` | `start_run` | `{cap}`; starts the queue runner (409 if one is running) |
| `GET /api/runs/latest` | `get_latest_run` | The latest run with its to-do list (404 if there's none) |
| `PUT /api/runs/{run_id}/todos` | `write_todos` | `{todos: [{text, claim_id, status}]}`; replaces the list |
| `POST /api/runs/{run_id}/claims/{claim_id}` | `take_claim` | Registers a claim with the run and starts it; 409 over the cap or if it isn't waiting |
| `POST /api/runs/{run_id}/finish` | `finish_run` | `{summary}`; 409 listing missed claims, if any |
| `POST /api/runs/{run_id}/fail` | `fail_run` | `{error}`; marks a crashed run failed |
| `GET /api/agent/instructions` | `get_agent_instructions` | Now `{queue, claim}` |

The claim gets a `failures` count, shown on the claim page. `claim_id` in a to-do is `null` for items that aren't a claim, such as "Check for missed claims". It is still a required field in the request.

## Phases

### Phase 1: The manual, section lookups and the safety rules in the backend

Seed the manual. Split both documents into sections. Add `list_sections`, `read_section` and `list_reads`. Add the `failures` column and the new `release_claim`. Guard `record_decision` against a second decision. Update `docs/SPEC.md`, so that the manual moves out of "Not for now" and into the rules ("Decisions follow the policy wording and the claims manual").

- [x] `uv run pytest backend` passes, with new tests for each of the below
- [x] `curl localhost:8000/api/documents/manual/sections` lists 14 sections, from "1. Purpose and scope" to "14. Records"; `.../wording/sections` lists 12; an unknown document is a 404
- [x] `curl -X POST localhost:8000/api/claims/CLM-1001/reads -d '{"document":"manual","number":9}'` returns the text of "9. Repeat claims", and `GET .../reads` then lists it; an unknown section number is a 404
- [x] A test fails a claim once: it goes back to `waiting` with `failures` 1 and the error recorded as a step
- [x] A test fails it a second time: it is `decided` as `refer` with payout 0, the "after two tries" reason and the section "Not decided by the agent"
- [x] A test records a $420 approval, then tries a second decision on the claim while it is still `in_progress`, and gets 409
- [x] `grep -n "Not for now" -A6 docs/SPEC.md` no longer lists the claims manual
- [x] `npm run check:python` passes with coverage of 80% or more

### Phase 2: Runs and the to-do list in the backend

Add the `runs` and `todos` tables and `start_run` (for now it starts a placeholder that phase 4 replaces), `get_latest_run`, `write_todos`, `take_claim`, `finish_run` and `fail_run`.

- [x] A test starts a run with cap 2 and gets 202; a second `start_run` while it's running gets 409
- [x] A test writes a to-do list of three items, then writes it again with one ticked off; `get_latest_run` returns the second list, in order
- [x] A test takes two claims on a run capped at 2; a third gets 409 naming the cap; taking one of the first two again after a failure is allowed
- [x] A test calls `finish_run` while a claim within the cap is still waiting and gets 409 naming it; once nothing is missed, the run is `finished` with its summary and end time
- [x] A test confirms a run capped at 2 counts as complete once two claims are taken and done, with the other 23 still `waiting`
- [x] `npm run check:python` passes

### Phase 3: The claim worker and its instructions

Rewrite `agent/main.py` around `work_claim(claim_id, run_id)` and `run_claim(claim_id, thread_id)`, the single-claim entry point that `run_agent` uses. The worker is a fresh `create_agent` for each claim:

- tools bound to the claim: `get_claim`, `get_policy`, `get_customer`, `list_sections`, `read_section`, `record_decision`, `pay_claim`
- `ModelRetryMiddleware` and `ModelCallLimitMiddleware(run_limit=12)`
- steps recorded by the code, as in the pilot
- any exception caught and passed to `release_claim`, with one line returned

Write `backend/instructions/claim.md` from the wording and the manual, and serve both instruction files.

- [x] A stub-model test works a claim through `list_sections` and `read_section` calls and a decline. The claim ends `decided`, and `list_reads` shows the sections in order
- [x] A test confirms the worker's tools take no `claim_id`, and that a stub calling `get_claim` gets the bound claim
- [x] A test confirms `get_policy_wording` is no longer one of the worker's tools
- [x] A test with a failing stub model confirms `work_claim` doesn't raise. It returns a line naming the error, and the claim is back in `waiting` with `failures` 1
- [x] A test confirms each worker starts with a fresh thread and only one user message: two claims worked in a row don't share messages
- [x] A test confirms the worker's system prompt is the `claim` text from `get_agent_instructions`
- [x] A test with a stub that keeps calling tools confirms the worker stops at 12 model calls, and the claim goes back to `waiting` with `failures` 1
- [x] `grep -rn "evals" agent/ backend/instructions/` finds nothing
- [x] `npm run check:python` passes

### Phase 4: The queue runner

Add `run_queue(run_id, thread_id)`, the runner as a `create_agent` with `ModelRetryMiddleware` and these tools:

- `list_waiting_claims`: id, type, amount and failures
- `write_todos`
- `work_claim(claim_id)`: `take_claim`, then the worker, then one line back
- `finish_run(summary)`

Write `backend/instructions/queue.md`. `start_run` now starts `run_queue`. If the runner crashes, the run is marked failed.

- [x] A stub-model test runs the queue with cap 2. The stub writes a to-do list, works two claims, ticks them off and finishes. The run is `finished` with the summary, the two claims are `decided`, and 23 are still `waiting`
- [x] A test where the stub tries a third claim on a cap of 2 gets the refusal back as text, and no third claim starts
- [x] A test where the first claim's worker fails confirms the run goes on to the next claim
- [x] A test where a claim fails once and the runner retries it confirms the retry is allowed and the claim is decided on the second try
- [x] A test where a claim fails twice confirms the claim is left for a handler and the run still finishes
- [x] A test where the stub calls `finish_run` early gets the missed claims back, works them, and then finishes
- [x] A test with a runner model that raises confirms the run is `failed` with the error and no claim is left `in_progress`
- [x] `npm run check:python` passes

### Phase 5: The dashboard

- **Queue page**: a "Run the queue" panel with a number field for the cap (it starts at the number of waiting claims) and a Start button. Below it, the latest run: its status, its to-do list with a chip for each item (To do in Cerulean, In progress in Marigold, Done in Sea Green, Left for a handler in Coral), and the summary once it has finished. The run, the list and the queue's counts refresh every second while the run is running.
- **Claim page**: a "What the agent read" panel listing each section read (document and section title), the failure count when it isn't 0, and steps as now.
- **Instructions page**: both sets of instructions, under "Running the queue" and "Working a claim".

- [x] Vitest tests with a stubbed `fetch` cover starting a run with a cap, the to-do list and its chips, polling while running, the summary, the reads panel, and both sets of instructions
- [x] `npm run check:ts` passes, with 80% coverage and no `any`
- [x] In the browser with the Playwright MCP server, with `npm run dev` and a run driven through the API: the to-do list appears, items change status as the list is rewritten, and the summary shows when the run finishes; a claim with recorded reads shows them; the instructions page shows both sets; light and dark mode follow the brand; the layout holds at phone width
- [x] Added during the build: there was no Playwright MCP server in the session, so the browser check ran as a Playwright script against a backend started by `e2e/server.py`, which switches the queue runner off so a run is driven through the API and no model is called

### Phase 6: End-to-end tests, the live trial and handover

- [x] An e2e test drives a run through the API (start, to-dos, take, decide, finish) and sees the to-do list fill in, get ticked off and show the summary on the queue page, with no model called
- [x] An e2e test records reads on a claim through the API and sees them on the claim page
- [x] The pilot's e2e tests still pass, updated for the new instructions page
- [x] `npm run check` passes in full
- [x] Added during the build: the first e2e run showed a race from the pilot. On a new database, two requests at once could both try to seed it, and one failed with "table claims already exists" (reproduced in 1 of 10 rounds with four threads). The queue page now makes two requests at once, so the backend now creates and seeds the database at startup; tested
- [x] Live trial, by hand: stop the backend, delete `backend/undercover.db`, start `npm run dev`, and start a run capped at 5 from the dashboard on the default model. Five claims are worked on their own, the to-do list fills in and is ticked off, each claim's steps and reads show the manual and wording sections it used, the summary appears, and the other 20 claims stay `waiting`
  - Result on 2026-11-11: five claims worked in about 21 minutes with no failures (three approved for $375.00, two declined), each reading 6 to 8 sections, with the to-do list ticked off and the summary shown. The summary miscopied the run id, as noted in `docs/STATUS.md`
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md` (the two entry points, the manual, the middleware) and `docs/STATUS.md` (what's built, how to run the queue with a cap, how to run one claim, known limits) describe the product as it now is

## Decisions

Reviewed and agreed with the student.

1. **Our own `write_todos` and `work_claim` instead of `TodoListMiddleware` and `deepagents`.** The brief asks us not to add another framework. The dashboard also needs the list and each claim's steps in the backend, not in the agent's memory. Both tools are only a few lines of code.
2. **The backend enforces the cap, retries and the missed-claim check.** The runner's instructions ask for these too, but a small model on a long run will sometimes forget. The cost is a few more API operations.
3. **"Left for a handler" is a `refer` with a clear reason, not a fifth state.** This keeps the spec's four states and the dashboard's chips. A handler sees it as a referral whose reason says the agent failed.
4. **Reads are recorded by the API, not taken from the model.** The claim page shows what the agent actually fetched, not what it says it read.
5. **The worker's call limit is 12 model calls per claim.** A claim needs about 8 to 12 tool calls (read the claim, the policy, the customer, list sections, a few reads, decide, pay). The model can make several of them in one turn, and the instructions ask it to, so a normal claim takes about 5 to 8 model calls. A claim that reaches 12 fails like any other failure: it goes back to the queue once, then is left for a handler. That keeps runs cheap and stops loops early.
6. **Groq's free tier.** A run of five claims makes many calls, and Groq's tokens-per-minute limit will cause 429s. Retries and backoff should absorb most of them, and a claim that still fails goes back to the queue, which is exactly what the harness is for. Expect the trial to take several minutes.
