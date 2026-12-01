# Plan: sending claims back, and the agent on AgentCore Runtime

Built from `docs/RUNTIME.md`, within `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md` and `docs/PROCESS.md`. The brief asks for its four steps in order, one phase each. After them, Phase 5 updates the documents and runs the live checks after one reseed, and Phase 6 reviews the whole build before handover. Each phase ends with a commit.

SIDENOTE (from the brief): For consistency with the course, please read `labs/week3day4_lab2.ipynb`, which deploys the agent on AgentCore Runtime and points the app at it, without running it. Where the notebook and this document differ, follow this document. The pause in step 1 was in the course's build for self-improvement, before the security build took it out: `git show week2day5-end:agent/harness.py` has its `wait_for_sign_off` node, and `git show week2day5-end:agent/service.py` its `resume_claim` route. Lab 1's `agentcore dev` also serves on port 8080, so stop it before `npm run dev`. Include this sidenote in your plan too.

I read the notebook. It tells us what the deployment expects:

- **The project:** `agentcore/agentcore.json` declares one runtime, `agent`, built as a zip from `runtime/`. Runtime starts `runtime/main.py`, which imports `app` from `agent.entrypoint` and calls `app.run()`.
- **The credentials:** each one is named after the setting the agent reads it from. The notebook writes their values to `agentcore/.env.local`, with the database on the transaction pooler (port 6543). The same file holds `UNDERCOVER_API`, `UNDERCOVER_GATEWAY_URL`, `UNDERCOVER_MEMORY_ID` and, here, `MODEL_NAME`.
- **The calls:** the notebook calls `invoke_agent_runtime` with a payload such as `{"operation": "health"}`, in a new session each time, and reads back the entrypoint's JSON.
- **The app on Lambda:** its role gets `bedrock-agentcore:InvokeAgentRuntime` on the runtime, and its environment gets `UNDERCOVER_AGENT_RUNTIME` set to the runtime's ARN.
- **The demo:** Dana starts a dispatch with 25 claim agents, which is one Runtime call for the whole dispatch. She sends one held claim back with a note, which the agent decides again in a new session. She signs off another, and a short session finishes it and saves it to the Memory.

Nothing in this plan creates anything on AWS. The tests never call a model, AWS, Supabase Auth or the Gateway.

## Where our build differs from the brief's notes

The notes describe the `week3day3-end` build. Where ours took another path, the plan follows the notes' intent.

| The brief's note | Our build | What we do |
|---|---|---|
| The security build took the pause out, and `week2day5-end` shows it | Ours kept it. `agent/graph.py` has a `sign_off` node that calls `interrupt()`, `harness.resume_claim` resumes with `Command(resume=...)`, and the service has a `resume_claim` route that the sign-off calls | Step 1 builds on what's there. It changes three things: an evaluation's copy no longer pauses, `remember` moves after the pause, and a resume reads the handler's answer from the app and refuses a claim that isn't paused |
| `record_decision`, `sign_off_claim` and `hold_payment` in `backend/main.py`; a decisions table; `SignsOffOverTheLimit` | They're in `backend/claims.py`, the decision is in columns on `claims`, and the check is `handler.can_approve_over_limit` | The send back goes in `backend/claims.py`, next to the sign-off, with the same check on the handler |
| `SignOffForm.tsx` inside `DecisionPanel.tsx` | `SignOff` lives in `dashboard/src/ClaimPanels.tsx` | Send back joins `SignOff` there |
| The graph's state keeps its own `decision` and `status` | `ClaimState` keeps `messages`, `claim_id` and `model_calls`. `graph.decided(messages)` looks for a successful `record_decision` result | `decided` looks only at the messages after the latest `HumanMessage`, which is the opening or a handler's note. That way a send back makes the graph forget the decision without a new state key. The app clears the claim's decision too, so `pay` and `after_decision`, which read the claim from the app, can't pay the old one |
| The `Database` dependency commits when the request ends | Our `Db` routes commit for themselves (`db.commit()`) | The start routes commit their check and write before they call the agent, then undo in a transaction of their own if the agent didn't take the work |
| The agent's credentials are `OPENROUTER_API_KEY`, `UNDERCOVER_API_KEY` and `DATABASE_URL` | `agentcore/agentcore.json` declares `GROQ_API_KEY` in place of `OPENROUTER_API_KEY` (commit `4edf9b5`), because the claim agent runs on Groq | The agent fetches every credential its deployment names (`AGENTCORE_CREDENTIAL_<NAME>_NAME`), so it takes whatever the project declares. **Something in the platform's files that stops the agent:** with `MODEL_NAME` unset, the check for hidden instructions needs `OPENROUTER_API_KEY`, which the runtime doesn't get. On Runtime the deployment has to set `MODEL_NAME`, and the notebook already does. `docs/STATUS.md` will say so. I leave `agentcore/` as it is |
| `python -m runtime.main` from the repo root serves the agent | This repo keeps `agent` in `src/undercover/`. Run from the root, `runtime/main.py` can't import `agent.entrypoint` | Nothing changes in the deployment, which puts `agent/` beside `main.py`. On the laptop, the runtime group's check and the brief's live check put `src/undercover` on the path: `PYTHONPATH=src/undercover` in bash, `$env:PYTHONPATH="src/undercover"` in PowerShell |
| The agent's service runs `run_claim` for the dashboard's Run agent button | `harness.run_claim` first calls `recover()`, which carries on every claim in progress | On Runtime, a second session would take claims that a dispatch in another session is working. So `run_claim` works only the claim it names, and the next dispatch carries on any claim left in progress, as the spec already says |
| Runs have no column for why they stopped | Ours have `error`, filled in only when a run fails | Runs and rounds each get a `stop_reason` column. `error` stays for failures |

## Layout

New modules, and what each one holds:

- `src/undercover/agent/entrypoint.py`: the AgentCore app. It makes `app = BedrockAgentCoreApp()` with one `@app.entrypoint`, checks the key off Runtime, reads the payload into its operation, and hands it to `operations.py`. It also holds `in_background(name, work)`, which registers the work with `app.add_async_task`, runs it on a thread and always completes the task (it needs the app, so it lives beside it). It holds no work of its own.
- `src/undercover/agent/operations.py`: the agent's operations as pydantic models, one per payload, joined in a union keyed on `operation`, with `take(operation)`, which checks each one and returns the work it starts. This takes the place of `service.py`, which goes.
- `src/undercover/agent/readiness.py`: getting ready once per process, on the first request. It reseeds `random`, fetches each credential from AgentCore Identity on Runtime, checks the agent's key and opens the checkpoint pool. It also holds `on_runtime()`, which is true when the deployment set any `AGENTCORE_CREDENTIAL_*_NAME`.
- `src/undercover/agent/heartbeat.py`: `heartbeat(send)`, a context manager that calls `send()` every minute on a daemon thread until the work ends. It holds no knowledge of runs, rounds or claims.
- `src/undercover/backend/agent_runtime.py`: the app's two ways of reaching the agent. `post_local(payload)` posts to `/invocations` at `UNDERCOVER_AGENT` with `Authorization: Bearer <key>`. `invoke_runtime(payload)` calls `invoke_agent_runtime` with a new session id. Both turn the outcome into one result or one exception. `agent_service.py` keeps the named calls (`work_run(run_id)`, `resume_claim(claim_id)` and the rest) and picks the route.
- `src/undercover/backend/send_backs.py`: the send back, and taking a sent-back claim (`send_back_claim`, `take_claim`), with the `send_backs` table's reads.
- `src/undercover/backend/work.py`: one piece of the agent's work at a time. It holds `starting(db)`, which takes the lock row, marks quiet work stopped and refuses with a 409 that names what's going. It also holds the heartbeat routes for runs and rounds, and `quiet(heard_at)`, the five-minute rule.

Changed:

- `agent/graph.py`: `after_decision` ends for an evaluation's copy instead of pausing. `sign_off` interrupts, then reads the handler's answer from the app and routes with `Command`: to `remember` after a sign-off, or to `agent` after a send back, with the note as a `HumanMessage` and `model_calls` back at 0. `remember` runs after any end of the work: a decision with no pause, after a payment, or after a sign-off.
- `agent/claims.py`: the text that frames a handler's note (step 2, item 5), and `to_dispatch` taking sent-back claims and leaving alone the claims a resume holds.
- `agent/harness.py`: `resume_claim(claim_id)` reads the claim's answer from the app, refuses a claim whose thread has no interrupt waiting (`graph.get_state(config).interrupts`), takes a sent-back claim, and holds it with a heartbeat. `run_claim` works only the claim it names. `paused(claim)` is the check.
- `agent/checkpoints.py`: `prepare_threshold=None`.
- `agent/api.py`: loses `create_dispatch`, `create_evaluation` and `stop_runs`. It gains `take_claim`, `heartbeat_run` and `heartbeat_claim`. The improver's client loses `create_round`, `record_decision` and `stop_open_rounds`, and gains `get_proposal` and `heartbeat_round`.
- `agent/improver.py`: `start_round(round_id)` and `carry_on(round_id, proposal_id)` take a round the app created. `carry_on` reads the review from the app.
- `backend/claims.py`, `runs.py`, `evaluations.py`, `rounds.py`: the start routes go through `work.starting`. The sign-off becomes a conditional update. New statuses and columns are in `tables.py` and `models.py`.
- The dashboard: the `sent_back` status, Send back on the sign-off panel, the decisions that were sent back on the claim page, and a run's or a round's stop reason.
- `runtime/` and `agentcore/` stay as the platform team wrote them.

## Built-ins we use

| Need | Built-in | Notes |
|---|---|---|
| The pause and its answer | `interrupt()` in a node of its own, `Command(resume=...)`, `Command(goto=..., update=...)` | Nothing goes before the `interrupt()` in `sign_off`, since LangGraph runs it again from the top |
| Is a claim paused? | `graph.get_state(config).interrupts` (`StateSnapshot.interrupts`, checked in langgraph 1.2.24) | `next` names the pause before it has run, so we read `interrupts`, not `next` |
| Routing after the answer | `Command` with `goto`, with `destinations` on the node | As `pay` already does |
| The AgentCore app | `BedrockAgentCoreApp`, `@app.entrypoint` with `context`, `add_async_task` and `complete_async_task`, its own `/ping` | We write no ping and no busy flag. Its `HTTPException` gives the 400s and the 401 |
| Credentials on Runtime | `requires_api_key(provider_name=...)` from `bedrock_agentcore.identity.auth` | Applied while getting ready, on the request's thread, because it reads the token Runtime sends with the request |
| Checking payloads | pydantic, a discriminated union on `operation` with `TypeAdapter` | Its `ValidationError` text becomes the 400's detail |
| Calling Runtime | boto3 `invoke_agent_runtime`, with `Config(retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=20)` | botocore's `ConnectionError` means not sent, `ClientError` means an error answer, and anything else after sending means it may have arrived |
| One start at a time | A conditional `UPDATE` of one row in a transaction, then the check and the insert, then commit | Our `finish_run` is the model. It holds on SQLite and on Postgres through either pooler |
| The heartbeat | No built-in fits: LangGraph and the AgentCore app don't tell the app anything | A small `threading.Event` loop in `heartbeat.py`, stopped when the work ends |

## Phases

### Phase 1: The claim approval comes back (step 1)

What it builds: the pause as the brief describes it, built on the `sign_off` node we already have, with the answer read from the app.

- **Graph:** `after_decision` sends a claim waiting for sign-off to `sign_off`, unless it's an evaluation's copy. A copy ends there, so `work_in_run` no longer needs to clear a copy's thread, and `claims.finished_copy` goes. `sign_off` calls `interrupt({"claim_id": ...})`, then reads the claim. Signed off and paid goes to `remember`, then to the end. The graph is now `agent → remember → after_decision` for a decision with no pause, `pay → remember`, and `sign_off → remember`, so a claim is saved to memory only once its work has ended. A payment the Gateway refuses still holds the claim and goes to `sign_off`.
- **Harness:** `paused(thread_id)` checks for a waiting interrupt. `resume_claim(claim_id)` refuses a claim that isn't paused with `NotPaused(reason)`, and otherwise resumes with `Command(resume=True)`. The answer comes from the app's record, never from the payload. It works the claim outside any run, on the current version.
- **Service:** the existing `resume_claim` route checks `paused` before it answers, and refuses with a 409 and the reason. The service goes in Phase 3. This phase keeps it working.
- **App:** `sign_off_claim` becomes a conditional update: `UPDATE claims SET signed_off_by=…, signed_off_at=… WHERE claim_id=? AND status='awaiting_signoff'`, checking the row count, with a 409 when it's 0. Then it pays. It answers with the claim whatever happens to the call to the agent. `agent_service.resume_claim` logs a warning when the call fails.

Success criteria:

- [x] `test_graph.py`: an approval over the limit pauses with an interrupt on the thread and the claim waiting for sign-off. `graph.get_state(config).interrupts` has one entry, and the stand-in memory has nothing saved.
- [x] `test_graph.py`: a payment the Gateway refuses holds the claim and pauses.
- [x] `test_graph.py`: an evaluation's copy over the limit ends with no interrupt, and the run counts it as handled.
- [x] `test_graph.py` and `test_memory.py`: a resume after a sign-off ends the work, records no new decision, makes no payment from the agent and saves the claim to the stand-in memory once.
- [x] `resume_claim` refuses a claim that isn't paused, with the reason, both for a decided claim and for a claim waiting for sign-off whose thread has no interrupt.
- [x] `test_lifecycle.py`: two sign-offs at once give one payment and one 409. A sign-off whose call to the agent fails still answers 200 with the paid claim, and logs a warning.
- [x] `grep -n "finished_copy" -r src/undercover` finds nothing.
- [x] Live (run in Phase 5, after the one reseed): CLM-1003 paused at $3,750, Dana's sign-off paid it once, and the agent's resume ended its thread (no interrupt left). See "Live checks".
- [x] `npm run check` is green. Commit.

### Phase 2: Sign off or send back (step 2)

What it builds: a senior handler can send a held approval back with a note, and the agent decides the claim again.

- **Data:** a new status, `sent_back`, in `Status` (backend and `api.ts`). A `send_backs` table holds one row per send back: `claim_id`, `position`, the decision that was sent back (`decision`, `payout`, `reasons`, `policy_section`, `calculation`, `decided_by`, `decided_at`, `manual_version`), `note`, `sent_back_by` (the handler's name) and `sent_back_at`. `Claim` gets `sent_back: list[SendBack]`, oldest first. `claims` gets `resume_heard_at`. `ClaimSummary` gets `held_by_resume: bool`, worked out in the app from `work.quiet`.
- **`send_back_claim`** (`POST /api/claims/{id}/send-back`, signed-in handler, `SendBackIn(note)` with `min_length=1, max_length=1000`): it refuses a copy (409) and a handler who can't sign off over the limit (403). A conditional update moves the claim from `awaiting_signoff` to `sent_back`, clearing the decision columns and `payment_refused_by_gateway`, with a 409 if no row changed. In the same transaction it inserts the `send_backs` row and adds the note as a `note` step ("Sent back by Dana Whitfield: …"), then commits. After that it asks the agent to resume the claim, and answers with the claim whatever the call does, logging a warning on failure.
- **`take_claim`** (`POST /api/claims/{id}/take`, agent's key only, `TakeIn(thread_id)`): a conditional update from `sent_back` to `in_progress`, which sets `resume_heard_at` when the caller is a resume. Only the first caller gets it, and the others get a 409. `POST /api/claims/{id}/heartbeat` (key) sets `resume_heard_at`. A dispatch's own take leaves `resume_heard_at` empty.
- **Agent:** `resume_claim` on a sent-back claim calls `take_claim`, then resumes the thread inside `heartbeat(lambda: api.heartbeat_claim(id))`. `sign_off` reads the claim after its interrupt. When the latest send back has no decision after it, it returns `Command(goto="agent", update={"messages": [HumanMessage(claims.handler_note(send_back))], "model_calls": 0})`. `claims.handler_note` frames the note in code: a senior handler's review, checked against the wording and the manual, and a referral giving the reason when the wording doesn't support it. A new decision goes through the same `record_decision`: one over the limit pauses again, and one within it is paid.
- **Dispatch:** `claims.to_dispatch` takes `sent_back` claims with the waiting ones, oldest first, and leaves out an `in_progress` claim with `held_by_resume`. `work_in_run` takes a sent-back claim with `take_claim`. If its thread is paused, it resumes with the note, as above. If its thread has no saved progress, it starts it again from the opening.
- **Instructions:** `backend/instructions/claim.md` changes only the sentence that says a decision can't be changed afterwards.
- **Dashboard:** the queue's status chip and filter know "Sent back". `SignOff` shows Sign off and Send back, the second with a required note of up to 1,000 characters and a count. The claim page shows each decision that was sent back, under the current one, with its note, who sent it back and when. It shows "Waiting for the next dispatch" on a sent-back claim the agent hasn't taken. All of it goes through `api.ts`.

Success criteria:

- [x] `backend/tests/test_send_back.py`: it refuses a copy (409), a claim not waiting for sign-off (409), a handler who can't sign off over the limit (403), an empty note and one over 1,000 characters (422).
- [x] A sign-off and a send back at the same moment: exactly one goes through, and the other gets a 409.
- [x] After a send back: the claim is `sent_back` with no decision. `sent_back[0]` holds the decision, the payout, the note, who and when. The note is a step.
- [x] A sent-back claim is taken once when the resume and a dispatch both ask: one 200 and one 409.
- [x] A dispatch started during a resume leaves the claim alone (`held_by_resume`), and takes it once the resume has been quiet for five minutes.
- [x] `agent/tests/test_send_back.py`: a resumed sent-back claim gives the model the note as a `HumanMessage` naming who sent it back, with `model_calls` at 0. A new decision within the limit is paid, and one over the limit pauses again.
- [x] A send back the agent never received, because the call failed, is worked by the next dispatch, which resumes the paused thread with the note.
- [x] `grep -n "can't be changed" src/undercover/backend/instructions/claim.md` finds nothing. `grep -rn "sent_back\|send-back" src/undercover/dashboard/src --include=*.tsx` finds the calls only through `api.ts`.
- [x] vitest covers the Send back form (note required, the limit, the call) and the claim page's earlier decisions. An e2e test sends a claim back as Dana and sees the "Sent back" status, the note and the earlier decision.
- [x] Live (run in Phase 5, after the one reseed), in part: a claim sent back with a note is decided again by the agent, and the claim page shows both decisions and the note. Checked through the Playwright MCP server.
- [x] `npm run check` is green. Commit.

### Phase 3: The agent as an AgentCore app (step 3)

What it builds: `agent/entrypoint.py` in place of the FastAPI service, ready to run on the laptop or on Runtime, and the app's two routes to it.

- **Dependencies:** `bedrock-agentcore` (1.24 or later, checked against the installed package when added) joins the project. A `runtime` group lists exactly what the agent imports on Runtime: `bedrock-agentcore`, `langgraph`, `langgraph-checkpoint-postgres`, `langgraph-checkpoint-aws`, `langchain`, `langchain-openai`, `langchain-mcp-adapters`, `mcp`, `httpx`, `psycopg[binary]`, `psycopg-pool`, `pydantic` and `boto3`. The final list is whatever makes `runtime.main` import. `boto3` joins `server`. Ruff and pyright cover `runtime/`.
- **Operations (this phase):** `health`, `start_dispatch {agents}`, `start_evaluation {agents, eval_set, tiny}`, `start_round {handler_id}`, `answer_proposal {round_id, proposal_id, decision, reason, handler_id}`, `run_claim {claim_id}` and `resume_claim {claim_id}`. Their inputs match the service's routes, except that `concurrency` becomes `agents`, as the brief's example has it. Each answers `{"accepted": true}` or `{"refused": reason}` for what the service answered with a 409. An unknown operation, or an input missing or wrong, gets `HTTPException(400, <what's wrong>)`. The in-process lock moves here unchanged, and Phase 4 takes it out.
- **In the background:** each operation checks, registers `app.add_async_task(name)`, starts a thread and answers. The thread's `finally` calls `app.complete_async_task(id)`.
- **Getting ready** (`readiness.ready()`, under a lock, once): `random.seed()`. On Runtime, for each `AGENTCORE_CREDENTIAL_<NAME>_NAME`, it applies `requires_api_key(provider_name=…)` to a function that puts `api_key` into `os.environ[NAME]`. Then it checks `UNDERCOVER_API_KEY`, opens `checkpoints.pool` and, this phase only, stops cut-off runs and rounds. A failure raises, so the request answers with the error, and the next request tries again. `health` gets ready too.
- **The key:** off Runtime, every operation except `health` needs `Authorization: Bearer <UNDERCOVER_API_KEY>` (`context.request_headers`, compared with `secrets.compare_digest`), or gets a 401. On Runtime no key is asked for.
- **App side:** `agent_runtime.post_local` and `invoke_runtime` (session id `uuid4().hex + uuid4().hex[:1]`, 33 characters). Both give `Accepted`, or raise `AgentRefused(reason)`, `AgentNotTaken(error)` (never sent, never connected, an error answer) or `AgentMayHaveIt(error)` (sent, then a timeout or an answer cut off). `agent_service` picks Runtime when `UNDERCOVER_AGENT_RUNTIME` is set, in the region from the function's environment. The routes map refused to 409 with the reason, not taken to 503 as today, and may-have-it to 504 "The agent may have started it. Reload the page to see whether it went through". The sign-off and the send back still answer with the claim.
- **Laptop:** `dev:agent` becomes `uv run --env-file .env -m uvicorn agent.entrypoint:app --host 127.0.0.1 --port 8080 --reload --reload-dir src/undercover/agent`. `UNDERCOVER_AGENT` defaults to `http://127.0.0.1:8080`. `check:runtime` runs `uv run --isolated --only-group runtime python -c "import sys; sys.path.insert(0, 'src/undercover'); import runtime.main"` and joins `check`. pytest's setup and the e2e backend blank `UNDERCOVER_AGENT_RUNTIME`.
- **E2E stand-in:** it answers `POST /invocations` (recording each payload, and answering `{"accepted": true}`) and `GET /ping`, and Playwright waits on `/ping`.
- `service.py` and `test_service.py` go. Their tests move to `test_entrypoint.py`, including the check of every operation's input. `__main__.py` (`uv run -m agent CLM-1001`) stays.

Success criteria:

- [x] `test_entrypoint.py` (Starlette `TestClient`, stand-ins for the work and for `requires_api_key`): importing `agent.entrypoint` opens no pool and reads no setting, checked by patching `checkpoints.pool` and `os.environ` access. On Runtime the first request fetches each credential into its setting once, and a second request fetches nothing.
- [x] Each operation accepts work and refuses it. A payload with an input missing and an unknown operation each get a 400 that names the problem.
- [x] `/ping` says `HealthyBusy` while stand-in work is blocked, and `Healthy` after it finishes, and after it raises.
- [x] Off Runtime, a request without the key gets a 401, a wrong key gets a 401, and `health` without a key gets `{"healthy": true}`. On Runtime, no key is needed.
- [x] Getting ready that fails answers with the error, and the next request gets ready.
- [x] `test_agent_runtime.py` with stand-ins for `httpx` and the boto3 client: the Bearer key on the laptop route; a 33-character session id and one attempt on the Runtime route; and on both, the payload sent, an acceptance, a refusal passed on as a 409, a failed connection and an error answer as not taken, and a timeout or a cut-off answer as may-have-it, with nothing changed in the database.
- [x] `npm run check:runtime` passes, and `npm run check` runs it.
- [x] `grep -rn "agent.service\|8002" src/undercover package.json playwright.config.ts docs/PROCESS.md` finds nothing.
- [x] Live: with `npm run dev` stopped, `PYTHONPATH=src/undercover uv run --env-file .env --isolated --only-group runtime python -m runtime.main` serves on 8080, and posting `{"operation": "health"}` to `/invocations` answers `{"healthy": true}`.
- [x] `npm run check` is green. Commit.

### Phase 4: The app keeps one run at a time (step 4)

What it builds: the app creates the work and keeps one piece at a time, and the agent works only what it's handed.

- **Data:** a `locks` table with one row (`name='agent_work'`), seeded. `runs` gets `stop_reason` and `heard_at`. `rounds` gets `stop_reason` and `heard_at`. `Run`, `Round` and their dashboard types show `stop_reason`.
- **`work.starting(db)`:** it runs an `UPDATE locks SET taken_at=now WHERE name='agent_work'` first, which holds the row on Postgres and begins SQLite's write transaction. Then it marks quiet work stopped with "The agent stopped answering". Quiet means a running run, or a working round, whose `max(started_at, heard_at)` (or, for a round after a review, the review time) is over five minutes old. A stopped round stops its running evaluation too. Last, it raises a 409 naming what's still going ("A dispatch is running", "An evaluation is running", "Round 3 of the improver is working"). A round counts as working while it's open, unless a proposal waits for review.
- **Start routes** each do the check and their write in one short transaction, then commit, then call the agent:
  - `start_dispatch` creates the run (`new_run`, with the current version's settings, now worked out in the app from `configuration.current_version` and the `MODEL_NAME` rule) and calls `work_run(run_id)`.
  - `start_evaluation` does the same with the set and `tiny`.
  - `start_round` creates the round (the body of today's `create_round`) and calls `work_round(round_id)`.
  - `answer_proposal` records the review (the body of today's `record_proposal_decision`) and calls `carry_round_on(round_id, proposal_id)`.
  - When the agent didn't take it: the run is stopped with the error as `stop_reason`, the new round is stopped, or the review is cleared so the proposal waits again. This happens in a new transaction, and the handler gets today's answer. May-have-it changes nothing.
- **The run model now lives in the app:** the run's settings (version, model, effort) move from `harness.run_settings` to the backend, since the app creates runs. The agent keeps `model_settings` to build the model. Both follow the same `MODEL_NAME` rule. `docs/TECH_STACK.md` will say so.
- **Agent operations:** `work_run {run_id}`, `work_round {round_id}` and `carry_round_on {round_id, proposal_id}` replace the four starts, beside `run_claim`, `resume_claim` and `health`. They refuse a run that isn't running, or a round that isn't open. The work runs inside `heartbeat` (runs: `api.heartbeat_run`; rounds: `heartbeat_round`, which covers its evaluation). A failure stops only that run (`fail_run`) or round (`stop_round` by id, with its running evaluation). The in-process lock, `stop_runs`, `stop_open_rounds` and the routes only they used go, as do `create_dispatch`, `create_evaluation`, `create_round` and `record_proposal_decision` (`docs/CODE_STANDARDS.md`: remove an operation once nothing calls it). The round's own evaluations are still created by the agent through `create_round_evaluation`.
- **Getting ready** no longer stops anything.
- **E2E stand-in:** it records every payload and takes the work, and does nothing else. Each test that starts work plays the agent and finishes or stops that work through the app with the agent's key (`finishRuns`, `fail_round`), so a later start isn't refused. Built this way rather than having the stand-in finish the work itself: the tests that play out a dispatch on the dashboard add claims to a run that must still be running. The tests now run one at a time (`workers: 1`), since they share one database and the app keeps one piece of work going at a time.
- **The run's model:** the app creates a run with the current version's model and effort, and the agent records the ones it works with as it starts (`record_run_model`), since only the agent knows `MODEL_NAME` on Runtime; the app on Lambda doesn't have it.
- **A circular import** (`configuration` → `version_scores` → `evaluations` → `runs` → `configuration`) is broken by moving the reads of versions into `backend/versions.py`.

Success criteria:

- [x] `test_work.py`: a second start is refused with a 409 naming what's going, while a dispatch, an evaluation or a working round is going. A round waiting for review doesn't block a dispatch.
- [x] Two starts at the same moment, from two threads on SQLite: one run created and one 409.
- [x] A start after the work went quiet for five minutes (time patched) marks it stopped with "The agent stopped answering", and goes ahead. A round stopped this way stops its evaluation.
- [x] A start the agent didn't take leaves the run stopped with the reason, and the handler gets a 503. A timeout leaves the run running, with a 504 and its message. A review the agent didn't take is cleared, and the proposal waits again.
- [x] Agent tests: a failed run stops only itself, and a second running run is untouched. `work_run` refuses a finished run, and `work_round` refuses a stopped round. A resume runs beside a dispatch. The heartbeat calls the app while the work runs and stops after it.
- [x] `grep -rn "create_dispatch\|create_evaluation\|stop_runs\|stop_open_rounds\|run_lock" src/undercover` finds nothing.
- [x] The dashboard shows a run's and a round's stop reason (vitest), and the e2e tests pass with the app creating runs, rounds and reviews.
- [x] Live, in part: a second dispatch while one runs is refused ("Not now: a dispatch is running"). The N=25 dispatch wasn't run (Groq's free tier).
- [x] `npm run check` is green. Commit.

### Phase 5: The documents, then the live checks

- `docs/SPEC.md`: the send back (who, the note, the agent deciding again, more than once), the app keeping one piece of work at a time, and the agent on Runtime among the rules.
- `docs/TECH_STACK.md`: the AgentCore app and its operations, the two routes, the runtime group, getting ready, the one-at-a-time rule in the app, and the Deployment section's runtime `agent` with its settings, as the brief lists them.
- `docs/PROCESS.md`: `npm run dev` on 8080, `check:runtime`, and stopping `agentcore dev` first.
- `docs/CODE_STANDARDS.md`: `entrypoint.py`, `operations.py` and `readiness.py` in the agent's paragraph, and `agent_runtime.py` as the app's one way to the agent.
- `docs/STATUS.md`: the build, the known gaps (a sign-off whose call to the agent fails is never saved to memory; on Runtime the check needs `MODEL_NAME`, since the project declares no OpenRouter key), and how to run it.
- `docs/notes/week3_deployment.md`: point 1 of "Before you run it in this repo" now says the repo is at RUNTIME.

Then the live checks, after one `npm run seed`, with `npm run dev`, on the direct route with memory off. The brief names the default model. Before running, I'll check the provider's limits (`docs/PROCESS.md`): Groq's free tier allows about five claims a day, and a dispatch at N=25 needs a paid tier.

- [ ] A dispatch at N=25 that works the queue. Not run: it needs a paid Groq tier (you chose the trimmed set).
- [x] Signed in as Dana Whitfield: one claim over the limit sent back with a note and decided again (taken and resumed; the new decision failed on Groq's request size and was left for a handler), and another signed off.
- [ ] An evaluation of the evaluation set's five tiny claims. Not run (you chose the trimmed set).
- [x] The claim pages checked through the Playwright MCP server, in light and dark mode.
- [x] The agent's health check through `runtime/main.py` on the laptop.
- [x] What the runs spent, from the usage records, written under "Live checks".
- [x] Commit.

### Phase 6: Review before handover

- [x] Review `git diff <Phase 1's first commit>^` against `docs/CODE_STANDARDS.md` and the list in `docs/PROCESS.md`: the agent reached two ways, settings named twice, a module holding two concerns (watch `operations.py` and `work.py`), hand-written machinery where LangGraph or the AgentCore app has a built-in, claim rules in the harness, matching on another service's text (the 409s are read by status, never by text), dead operations and test-only parameters.
- [x] Write each finding and its fix below, under "Review before handover".
- [x] `npm run check` is green with `.env` moved out of the way: 404 Python tests at 98% coverage, the server, context and runtime groups' imports, 63 dashboard tests and 17 end-to-end tests.
- [x] Commit.

## Review before handover

I reviewed `git diff b306869^` against `docs/CODE_STANDARDS.md` and the list in `docs/PROCESS.md`.

- **Saved progress read two ways.** `harness.carrying_on` asked the graph for its interrupts and then opened a second saver to look for saved progress. Fixed: one `get_state` on the claim's own graph gives both.
- **The hand-over to the agent lived with runs.** `handing_to_the_agent`, which undoes work the agent didn't take, sat in `backend/runs.py`, yet the rounds used it too. Fixed: it moved to `backend/work.py`, beside `starting`, so one module holds the starting and the handing over of the agent's work.
- **The stand-in's calls read two ways.** `pilot.spec.ts` fetched the stand-in's calls itself while the other specs used the new `agentCalls` helper. Fixed: every spec uses the helper.
- **Found earlier and fixed during the build:**
  - `recover()` lost its last caller once `run_claim` stopped carrying other claims on, so it went; the tests carry claims on with a helper.
  - `RoundIn` and `ProposalDecisionIn` went with the routes they served.
  - A circular import was broken by `backend/versions.py`.
  - `improver_api.create_evaluation` was renamed `create_round_evaluation`, after the operation it calls.
- **Kept, with the reason:**
  - `agent/operations.py` names a round's ended stages (`finished`, `stopped`) that `backend/models.py` also names, because the agent never imports the backend.
  - `harness.work` takes an optional graph that only the resume passes, since the resume has to build the graph before it answers, to check the claim is paused.
  - The heartbeat is a small thread of our own, since neither LangGraph nor the AgentCore app tells the app anything.

Nothing else turned up: no backend paths outside the clients, no matching on another service's text (a refusal is read from the agent's `refused` field and from status codes), and no claim rules in the harness (the note's framing is in `agent/claims.py`).

## Live checks

On 2026-12-01, after one `npm run seed` on Supabase, on the direct route with memory off, the trimmed set you chose. The default model, Qwen on Groq, couldn't run here: the check for hidden instructions, unset `MODEL_NAME`, goes to GPT-6 Luna on OpenRouter, whose key has a $0 limit (403), and with `MODEL_NAME=qwen/qwen3.8-27b` Groq's free tier refused the check's request outright (1,000 output tokens a minute). So, as in the CONTEXT build, `MODEL_NAME=openai/gpt-oss-120b` on Groq, for these runs only, not in `.env`.

- **The health check through `runtime/main.py`**, with `npm run dev` stopped and only the `runtime` group: `/ping` Healthy, `{"operation": "health"}` answered `{"healthy": true}`, and work without the key got a 401.
- **CLM-1010, sent back.** The first try failed on OpenRouter's 403 (try 1 of 2, back to the queue); the Qwen try hit Groq's limit, which leaves a claim in progress; carried on as the next dispatch would, it was approved at $1,300 and paused. Dana sent it back with a note: the app kept the decision with the note, who and when, the agent took it within seconds (`in_progress`) and resumed its thread with the note. It was refused an approval without a fresh calculation (the send back clears it), worked one out, and then its grown conversation passed Groq's free-tier 8,000 tokens a minute in one request (413). That was try 2 of 2, so the claim was left for a handler, as the rules say. The send back itself worked end to end; the re-decision needs a larger tier.
- **CLM-1003, signed off.** Approved at $3,750 and paused; Dana's sign-off paid it once, and the agent's resume (an async task of 4 seconds) ended its thread, with no interrupt left.
- **One at a time.** A dispatch started, and a second start got a 409, "Not now: a dispatch is running"; I then stopped the agent. Six minutes later, with the agent still down, a new start marked the first "The agent stopped answering" and, as the agent couldn't take the new one, stopped it with "The agent didn't take it: [Errno 111] Connection refused" and answered 503.
- **Marcus** sending back CLM-1003 got a 409 (it was already decided); the 403 for a handler who can't is covered by the tests.
- **The claim pages** (a Playwright script, signed in as Dana): CLM-1010 and CLM-1003 in light and dark mode, no page errors; CLM-1010 shows the Sent back panel with the $1,300 approval, Dana's note, who and when, and the note among the steps.
- **Spend:** 25 model calls on `openai/gpt-oss-120b`, 92,381 tokens in and 5,239 out, $0.0170 at the listed price (Groq's free tier charged nothing). The failed calls recorded nothing.

Not run: the dispatch at N=25 and the evaluation of the five tiny claims, which need a paid Groq tier.
