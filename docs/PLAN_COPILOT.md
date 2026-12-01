# Plan: the UnderCover Copilot

Built from `docs/COPILOT.md`, within `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md` and `docs/PROCESS.md`, on the RUNTIME build (`docs/PLAN_RUNTIME.md`). Six phases: the app's side, the Copilot's graph, the Copilot as an AgentCore app with its memory, the sidebar, the documents and live checks, and the review before handover. Each phase ends with a commit.

SIDENOTE (from the brief): For consistency with the course, please build the Copilot the way the course has built its agents. Its agent loop is a LangGraph `StateGraph` written by hand: a node that calls the model, LangGraph's `ToolNode`, and the loop between them, with a `PostgresSaver` checkpointer, as in `labs/week2day3.ipynb` and the claim agent's graph. Please don't use LangChain's `create_agent` for it. The pause before a sign-off is an `interrupt()` in a node of its own, resumed with `Command(resume=...)`, since LangGraph runs an interrupted node again from the top when it resumes, as the claim agent's wait for a handler is a node of its own. The handler's sign-in reaches the graph and its tools in the graph's context (`context_schema`, read through `ToolRuntime`), never in the config, whose values LangGraph saves with each checkpoint. The Copilot is an AgentCore app of its own, made with `BedrockAgentCoreApp`, with one entrypoint and each turn's work registered as an async task, as the claim agent's AgentCore app does, and it is synchronous throughout, as the claim agent is. `labs/week3day4_lab1.ipynb` and `labs/undercoverlab/` show a pause in one Runtime session resumed in another. Its memory is `AgentCoreMemoryStore` as a LangGraph store, as the claim agent's memory is, with the Memory itself made as in `labs/week3day3.ipynb`. It reaches the context layer over MCP with `MultiServerMCPClient`, as in `labs/week2day2.ipynb`, and through the Gateway as in `labs/week3day2_lab2.ipynb` and `labs/week3day3.ipynb`. `labs/week3day4_lab2.ipynb` deploys the claim agent and points the app at it, and `labs/week3day5_lab1.ipynb` deploys the Copilot beside it, so please match the names that notebook uses. Read these notebooks without running them. Where a notebook and this document differ, follow this document. Include this sidenote in your plan too.

I read `labs/week3day5_lab1.ipynb`. The other notebooks' patterns (the hand-written graph, the interrupt resumed in another session, `AgentCoreMemoryStore`, MCP through the Gateway) are the ones the CONTEXT and RUNTIME builds already follow here. The notebook expects these names:

- **The runtime:** a second runtime, `copilot`, beside `agent` in `agentcore/agentcore.json`, found after the deploy as `undercover_default_copilot`. Both are built from one package with the `runtime` group.
- **The Memory:** `undercover_copilot_memory`, with `userPreferenceMemoryStrategy` `handler_preferences` on `/handlers/{actorId}/preferences/` and `semanticMemoryStrategy` `handler_facts` on `/handlers/{actorId}/facts/`. The actor is the handler and the session is the conversation.
- **`agentcore/.env.local`:** the three credentials `GROQ_API_KEY`, `UNDERCOVER_API_KEY` and `DATABASE_URL` (the transaction pooler), and the settings `UNDERCOVER_API`, `UNDERCOVER_GATEWAY_URL`, `UNDERCOVER_MEMORY_ID`, `UNDERCOVER_COPILOT_MEMORY_ID` and, when set, `MODEL_NAME`.
- **The app on Lambda:** `UNDERCOVER_COPILOT_RUNTIME` set to the Copilot's ARN, beside `UNDERCOVER_AGENT_RUNTIME`, and an app role that may invoke both runtimes.
- **The health check:** `{"operation": "health"}`.

Nothing in this plan creates anything on AWS. The tests never call a model, AWS, Supabase Auth or the Gateway.

## Where our build differs from the brief

| The brief | Our build | What we do |
|---|---|---|
| The Copilot fetches `OPENROUTER_API_KEY` and `DATABASE_URL` from Identity | `agentcore/agentcore.json` declares `GROQ_API_KEY` in place of `OPENROUTER_API_KEY` (commit `4edf9b5`), and the notebook writes only Groq's key | The Copilot fetches every credential its deployment names except `UNDERCOVER_API_KEY`, which it never fetches, holds or sends. **On Runtime it runs on `MODEL_NAME` on Groq**, as the claim agent's check already does. `docs/STATUS.md` will say so. I'll add the `copilot` runtime to `agentcore.json` and nothing else there |
| The default model is GPT-6 Luna on OpenRouter | Your OpenRouter key has a $0 limit (the RUNTIME live checks hit it), and Groq's free tier refuses Qwen's requests | The code follows the brief: GPT-6 Luna at low effort, or `MODEL_NAME` on Groq. The live checks run on `MODEL_NAME=openai/gpt-oss-120b`, as the CONTEXT and RUNTIME checks did, unless you say otherwise |
| "Our app names the Copilot's model, as it names the security check's" | The agent chooses the check's model, and the app prices it | The Copilot chooses its model the same way (`MODEL_NAME`, else GPT-6 Luna) and reports each call's model and tokens. The app prices them from `data/models.json`, with GPT-6 Luna's price in `data/copilot_model.json` beside the check's |
| Our app treats any request that carries the agent's key as the agent's | The app's guards: `AGENT`, `AGENT_OR_HANDLER` (the shared reads, where the key wins) and `SIGNED_IN`. The key never stands in for a handler | The Copilot's client to the app has no way to send the key, and a test proves no request it makes carries `X-API-Key`. The guards stay as they are |
| A read of a dispatch or evaluation "a handler may use" | `GET /api/runs/{run_id}` is `AGENT` only, and `GET /api/evaluations/{run_id}` holds the handlers' decisions | `get_run` becomes `AGENT_OR_HANDLER`: a run holds the agent's answers, never the handlers'. The Copilot reads an evaluation's measures only from `list_evaluations`'s summaries, and none of its tools reaches `get_evaluation` |
| "The number of claim agents in our settings" | The settings have one such number, `round_concurrency` ("claim agents at once in the improver's evaluations") | The Copilot uses `round_concurrency` when the handler doesn't give N |

## Layout

**The app** (`src/undercover/backend/`):

- `conversations.py`: the conversations, their turns and their steps. A handler's routes cover:
  - creating a conversation and listing their own, newest first
  - reading one with its turns and steps
  - sending a message, which starts a turn
  - answering a confirmation

  The Copilot's routes, called with the handler's sign-in, record a step, finish a step, record a model call's usage, and finish, pause or fail a turn. Every route checks the conversation belongs to the signed-in handler, or answers 404.
- `copilot_service.py`: every call from the app to the Copilot. It names the operations (`turn`, `answer`) and picks the route: `/invocations` at `UNDERCOVER_COPILOT` (default `http://127.0.0.1:8081`), or `invoke_agent_runtime` on `UNDERCOVER_COPILOT_RUNTIME` with the conversation's id as the session id. Both reuse `agent_runtime.py`'s transport and its three outcomes: taken, not taken, maybe taken. On Runtime it retries a `ConflictException` (a session starting or stopping) up to three times over about four seconds. It never logs a payload, since each one carries a sign-in.
- New reads, all `SIGNED_IN`:
  - `find_customers` (`GET /api/customers/search?name=`, a required input) in `records.py`
  - `count_payouts_over_limit` (`GET /api/payouts/over-limit`: the claims in the queue paid over the approval limit, and how many carry a handler's sign-off) in `payouts.py`
  - `ClaimSummary` gains `customer_id`, so a customer's claims in the queue can be found from the queue

**The Copilot** (`src/undercover/agent/copilot/`, a part of its own):

- `entrypoint.py`: `app = BedrockAgentCoreApp()` with one entrypoint. Its operations are `health`, `turn {conversation_id, turn_id, sign_in}` and `answer {conversation_id, turn_id, answer: "sign_off" | "cancel", sign_in}`. Each takes its work as an async task, as the claim agent's app does. No key is asked for: the sign-in rides in the payload and the app checks it on every call.
- `operations.py`: the payloads, checked with a pydantic union as in `agent/operations.py`, and the work each starts.
- `app_api.py`: every call the Copilot makes to the app, with `Authorization: Bearer <sign-in>` and never the key. It reuses `agent/api.py`'s client and refusal (`api.request` gains the headers it sends, so both share one client). The Copilot's reads and actions call only routes a signed-in handler may call.
- `graph.py`: the state, the nodes and the edges.
- `tools.py`: every tool, each a thin layer over `app_api.py` or the context layer's route.
- `turns.py`: running a turn. It asks the app who is signed in, builds the graph, recalls memory, streams the graph, records the steps, and finishes, pauses or fails the turn with the app.
- `memory.py`: the handler's memory, recalled and saved through `AgentCoreMemoryStore`, sharing `agent/memory.py`'s store factory.
- `success.py`: the success criteria, worked out in code from an evaluation's measures, the settings and the app's count of payouts over the limit.
- `instructions.md`: the Copilot's instructions, read on the first request.
- `runtime/copilot.py`: the file Runtime starts, `from agent.copilot.entrypoint import app; app.run()`. `runtime/copilot_policy.json` lets the runtime call the Gateway and use `undercover_copilot_memory-*`. In `agentcore/agentcore.json`, a `copilot` runtime (entry point `copilot.py`, `additionalPolicies: ["copilot_policy.json"]`). In `agentcore/cdk/lib/cdk-stack.ts`, `UNDERCOVER_COPILOT_MEMORY_ID` is added to `SETTINGS`. The stack already stages one package for every runtime.

**Shared with the claim agent and made general where needed:**
- `agent/readiness.py` takes the settings to skip, so the Copilot skips `UNDERCOVER_API_KEY`.
- `agent/memory.py`'s store takes the memory id.
- `agent/routes.py` gives the context layer's seven tools on either route.
- `agent/checkpoints.py` stays as it is: the Copilot's saver lives on its own process's pool.

**The dashboard:**
- `Copilot.tsx` holds the sidebar, beside the page in `App.tsx`.
- `CopilotCards.tsx` holds the step cards and the confirmation card.
- `Markdown.tsx` renders answers with `react-markdown` and `remark-gfm` for tables. Claim ids become links to the claim's page.
- `auth.ts`: `freshToken()` renews a sign-in with less than 20 minutes left.
- `api.ts`: the conversation routes.

## Built-ins we use

| Need | Built-in | Notes |
|---|---|---|
| The loop | `StateGraph` with a model node, `ToolNode` and conditional edges | As `agent/graph.py`. No `create_agent` |
| Per-turn sign-in | `context_schema` (`CopilotContext`), read by tools through `ToolRuntime` and by nodes through `Runtime` | Never in the state or the config, so it's never checkpointed |
| The pause | A tool returns `Command(goto="confirm", update=...)`, then `interrupt(card)` in the `confirm` node, resumed with `Command(resume=answer)` | Nothing before the `interrupt()` in its node. The card is worked out in the tool, from the app's records |
| Saved conversations | `PostgresSaver` on `checkpoints.saver()`, with the conversation's id as the thread | Works across Runtime sessions, as the claim graph's pause does |
| The call limit | A counter in the state, reset at the start of each turn, raising at 25, as the claim graph's `CALL_LIMIT` does | The `ModelCallLimitMiddleware` is `create_agent`'s, so it isn't available here |
| Memory | `AgentCoreMemoryStore.search` on `("handlers", handler_id)` and `put` of the message and answer under `(handler_id, conversation_id)` | As the claim agent's `memory.save`/`search` |
| Context layer | `routes.current()` on the Gateway or direct, through `mcp_calls.call` | Only the context target's tools on the Gateway |
| The AgentCore app | `BedrockAgentCoreApp`, `add_async_task`/`complete_async_task`, `requires_api_key` | As `agent/entrypoint.py` |
| Markdown | `react-markdown` with `remark-gfm` | A hand-written renderer of lists and tables would be a parser of our own. Both are small, maintained and need no `any` |
| Waiting for work | No built-in: polling a handler's read every 5 seconds in code, for up to 15 minutes | The brief asks for it in code, never by calling the model |

## Phases

### Phase 1: The app's side of the Copilot

What it builds: everything the Copilot and the sidebar need from the app, with the Copilot stood in for.

**Data.** `conversations` table:
- `conversation_id`: `str(uuid4())`, 36 letters, digits and hyphens, so it also serves as a Runtime session id and the Memory's session
- `handler_id`, `title` (the first question) and `created_at`

`copilot_turns` table:
- `turn_id`, `conversation_id`, `position`, `question`
- `status`: `working`, `waiting`, `done` or `failed`
- `answer`, `confirmation` (the card, as JSON), `error`
- `model_calls`, `input_tokens`, `output_tokens`, `cost`
- `started_at`, `answered_at` (when the handler answered a confirmation) and `ended_at`

`copilot_steps` table:
- `step_id`, `conversation_id`, `turn_id`
- `kind`: one of `memory`, `lookup`, `claims`, `customers`, `context`, `work` or `action`
- `tool`, `input` (its main input), `detail` (what was asked and what came back, trimmed to 2,000 characters, with a context answer's file and owner)
- `state`: `working`, `done`, `refused` or `failed`
- `reason`, `started_at` and `ended_at`

Seeding rebuilds all three, empty.

**Handler routes** (`SIGNED_IN`, owner only):
- **`start_conversation`:** creates a conversation with its first message, titled with it. New conversation in the sidebar only clears the view.
- **`list_conversations`:** newest first.
- **`get_conversation`:** with its turns and steps. A turn shows as `stopped` when it is `working` and 20 minutes have passed since the later of `started_at` and `answered_at`. A waiting turn is never shown as stopped.
- **`send_message`:**
  - It refuses with a 409 while a turn is working and not stopped, or while a confirmation waits.
  - It creates the turn (`working`), commits, then asks the Copilot `turn` with the sign-in from the request's `Authorization` header.
  - If the Copilot didn't take it, the turn fails with the reason, as RUNTIME's runs are undone. Maybe taken leaves it as it is.
  - It answers with the turn.
- **`answer_confirmation`** (`sign_off` or `cancel`): only while the turn is `waiting`. It sets `working` and `answered_at` with a conditional update, then asks the Copilot `answer`.

**Copilot routes** (`SIGNED_IN`, owner only, used by the Copilot with the handler's sign-in):
- `record_copilot_step`, which returns the step's id, and `finish_copilot_step`
- `record_copilot_usage`: the app prices each model call
- `finish_turn` (the answer), `pause_turn` (the card) and `fail_turn` (the error), each only while the turn is `working`

**Reads:**
- `find_customers(name)`: matches on every word of the name, whatever the case, as the context layer's search does. Each match comes with its policies and earlier claims.
- `count_payouts_over_limit`
- `ClaimSummary.customer_id`
- `get_run`, now `AGENT_OR_HANDLER`

**Calling the Copilot:** `copilot_service.py`, as above. `UNDERCOVER_COPILOT_RUNTIME` is blanked in pytest's setup and for the e2e backend.

Success criteria:

- [x] `test_conversations.py`:
  - a conversation is the handler's own (another handler gets 404 on every route)
  - one turn at a time (409 while working, and while a confirmation waits)
  - a stopped turn after 20 minutes (time patched), and a new message after it
  - a waiting turn is never stopped
  - a failed turn, and a message after it
  - a turn the Copilot didn't take fails with the reason
  - the confirmation answered only while waiting, and only once
- [x] The payload to the Copilot carries the request's sign-in, and no table, step, log line or warning holds it: a test greps the database file and `caplog` for the token.
- [x] `test_copilot_service.py` (stand-ins for `httpx` and boto3): the laptop route to `/invocations` at 8081 with no key; on Runtime, the conversation's id as the session id; a `ConflictException` retried up to three times; not taken and maybe taken.
- [x] `find_customers("stuart price")` finds Stuart Price with his policy and history. A name with no match gives `[]`. The name is required (422 without it).
- [x] `count_payouts_over_limit` gives `{paid_over_limit: 0, signed_off: 0}` after a seed, and `{1, 1}` after a sign-off over the limit. An evaluation's copies don't count.
- [x] `get_run` answers a signed-in handler. `test_routes.py` lists the new operations, and every one has an id, a summary and no optional inputs.
- [x] `npm run check` is green. Commit.

Built with three small changes, kept here:
- **No new price file.** GPT-6 Luna is already priced in `data/check_model.json`, the check's model and the Copilot's default, so `settings.price` covers the Copilot's calls.
- **One refusal for both AgentCore apps.** `AgentRefused` moved into `agent_runtime.py` beside the other outcomes, and `work.handing_to_the_agent` names who didn't take the work ("The agent", "The Copilot").
- **Two messages at the same moment** are kept apart by a unique turn position in each conversation.

### Phase 2: The Copilot's graph and tools

What it builds: the Copilot's agent loop, run in-process against the app, with a stub model.

**State.** `CopilotState` holds `messages`, `model_calls` (reset each turn) and `confirmation` (the card waiting, or none). `CopilotContext` holds `sign_in`, `handler` (from `/api/me`: id, name, whether they can sign off over the limit), `conversation_id`, `turn_id` and `route`.

**Nodes:**
- **`tidy`:** at a turn's start, it answers any tool call a stopped turn left open with "The turn stopped before this finished", so a new message works on a thread that stopped partway through a step.
- **`recall`:** looks up the handler's memories for the message, as a `memory` card, and adds what it found as a system note.
- **`model`:** the instructions and the conversation, counting calls up to 25.
- **`tools`:** a `ToolNode` with `wrap_tool_call` recording each card: working, then done, refused or failed. The app's refusals reach the model as tool errors, as the claim agent's do.
- **`confirm`:**
  - `interrupt(state["confirmation"])`.
  - On `sign_off` it calls `sign_off_claim` with the sign-in and adds a message saying it paid. On `cancel` it adds a message saying the handler didn't sign off.
  - It clears `confirmation` and goes back to `model`.

**Tools.** Each is a thin layer, named for its card.

Lookups:
- claims: `list_claims`, `get_claim` (with any decision sent back and its note), `get_claim_steps`
- customers and policies: `get_policy`, `find_customer(name_or_id)` (the customer's claims in the queue come from `ClaimSummary.customer_id`)
- the agent's work: `get_latest_dispatch`, `list_evaluations` (the summaries' measures only)
- settings: `get_settings` (the approval limit and the objectives)
- the context layer's seven tools, through the route

The agent's work:
- `start_dispatch(agents?)` and `start_evaluation(eval_set, tiny, agents?)`. N comes from `round_concurrency` when not given. Each returns the run's id from the app's answer.
- `wait_for_run(run_id)`: polls `get_run` every 5 seconds for up to 15 minutes, in code. It returns how the run ended, or that it's still going and where to follow it.
- `what_needs_a_handler()`: from the queue, the payouts held for sign-off, the claims referred or left for a handler, and the sent-back claims not yet worked.

Actions:
- `send_back_claim(claim_id, note)`.
- `sign_off_claim(claim_id)`:
  - It checks in code that the handler can sign off over the limit, the claim waits for sign-off, and it isn't a copy. Otherwise it refuses with the reason.
  - Then it reads the card from the records (claim, customer name, amount, the agent's reasons) and returns `Command(goto="confirm", update={"confirmation": card, "messages": [ToolMessage(...)]})`.

`check_success_criteria()` (`success.py`):
- It starts an evaluation of the whole held-out set at `round_concurrency` and waits for it.
- It reads that evaluation's `straight_through` and `accuracy`, the settings' accuracy objective and `count_payouts_over_limit`.
- It returns each criterion with its target, figure and whether it's met, all worked out in code.
- A refused start, a failed or stopped evaluation, or one still going gives no figures for the first two, and still gives the third.

**Instructions** (`instructions.md`): the goal, who it works for and what they may do, what it can see and do (and that anything else is done on the dashboard, naming where), the success criteria as the SPEC words them, and how to answer: briefly, in plain business English and US dollars, every figure from a tool. They script no steps.

**The model:** GPT-6 Luna on OpenRouter at low effort, or `MODEL_NAME` on Groq, through `harness`'s model factories.

Success criteria:

- [x] `test_copilot_graph.py` (stub model, in-process app):
  - the loop: a lookup, then an answer
  - every request to the app carries the handler's sign-in and none carries `X-API-Key`
  - a refusal reaches the model with the app's reason
  - the call limit stops at 25
  - `tidy` closes a stopped turn's open tool call
- [x] The pause:
  - a sign-off pauses with a card read from the records, not from the model's arguments
  - a graph built afresh on the same saved thread, answered `sign_off`, pays once and makes no earlier call again
  - `cancel` pays nothing, and the model is told
  - Marcus's request is refused before any pause
- [x] The sign-in is never saved: after a turn and a pause, no checkpoint (the in-memory saver's storage, serialized) contains the token.
- [x] `wait_for_run` (time patched) reports a finished dispatch, and stops at 15 minutes with where to follow the run, with no model call while it waits. A refused start passes on the app's reason.
- [x] `check_success_criteria`:
  - from an evaluation's measures, the settings and the count
  - with none paid over the limit (met, with why)
  - with a failed evaluation (no figures for the first two, the third still there)
- [x] `grep -rn "evaluations/{" src/undercover/agent/copilot` finds nothing, and no tool reaches the handlers' decisions.
- [x] `npm run check` is green. Commit.

Built with three changes from the plan, kept here:
- **Closing open tool calls.** A stopped turn's open tool calls are closed in `turns.close_open_calls`, before the new message goes in, rather than in a `tidy` node. A node runs after the new message is already added, which would put the answers out of order.
- **Two more modules.** `waiting.py` holds the wait, which the tools and the success criteria share, and `cards.py` records the cards.
- **Starting the evaluation is an action card.** `check_success_criteria` starts an evaluation, which changes something, so its card is an action.

### Phase 3: The Copilot as an AgentCore app, with its memory

What it builds: the Copilot served on its own, on the laptop and on Runtime, remembering each handler.

**Operations:**
- **`turn`:** `turns.start(...)` asks the app who is signed in. If the app doesn't accept the sign-in, the turn fails there, before any model call.
- **`answer`:** resumes the thread with `Command(resume=answer)`.

Each operation answers `{"accepted": true}` at once, runs as an async task, and refuses with `{"refused": ...}` a turn that isn't working.

**Getting ready:** `readiness.ready(skip={"UNDERCOVER_API_KEY"})` on the first request. It reseeds `random`, fetches the other credentials, opens the pool and reads the instructions. Nothing happens at import.

**Memory**, with `UNDERCOVER_COPILOT_MEMORY_ID` set:
- `recall` searches `("handlers", handler_id)` with the message, as a card.
- After a turn ends, it saves the handler's message and the answer under `(handler_id, conversation_id)`: no tool calls, no tool results, never the sign-in.
- Without the setting there is no store and no card.

**Laptop and Runtime:**
- `dev:copilot`: `uv run --env-file .env -m uvicorn agent.copilot.entrypoint:app --host 127.0.0.1 --port 8081 --reload --reload-dir src/undercover/agent`, added to `npm run dev`.
- `runtime/copilot.py`, `runtime/copilot_policy.json`, the `copilot` runtime in `agentcore/agentcore.json`, and `UNDERCOVER_COPILOT_MEMORY_ID` in the stack's `SETTINGS`.
- `check:runtime` also imports `runtime.copilot`.

Success criteria:

- [x] `test_copilot_entrypoint.py` (Starlette `TestClient`, stand-ins for the turn and for Identity):
  - health
  - a turn and an answer accepted, with the ping busy until they end
  - a wrong payload gets a 400
  - importing opens nothing
  - on Runtime every credential but `UNDERCOVER_API_KEY` is fetched once
  - no key is asked for
- [x] A turn whose sign-in the app refuses fails before any model call: the stub model is never called.
- [x] `test_copilot_memory.py` (stand-in store):
  - the recall searches only the signed-in handler's namespace, never a name from the message
  - it shows as a card with what it found
  - the saves hold the message and the answer only, no tool output and no token
  - no memory without the setting
- [x] `npm run check:runtime` imports `runtime.main` and `runtime.copilot`. `PYTHONPATH=src/undercover uv run --env-file .env --isolated --only-group runtime python -m runtime.copilot` answers `{"healthy": true}` on 8080.
- [x] `git diff` on `agentcore/` and `runtime/` shows only the `copilot` runtime, its policy file, its start file and the one setting.
- [x] `npm run check` is green. Commit.

Built with two changes from the plan, kept here:
- **Getting ready is split.** `readiness.py` has `prepare(skip)`, shared by both apps (reseeding, fetching the credentials but those skipped, opening the pool), and the claim agent's own `ready()`, which also checks for its key. The Copilot's app gets ready with the agent's key skipped.
- **`in_background` is shared.** It moved to `agent/background.py` and takes the app, so both AgentCore apps use one copy.

### Phase 4: The sidebar

What it builds: the Copilot in the dashboard, polished and following `docs/BRAND.md`.

**Layout:**
- A right-hand sidebar on every signed-in page, open on first sign-in.
- It collapses to a slim tab with its own icon (inline SVG); the choice is remembered in `localStorage`.
- On windows under 1,100 pixels wide it opens over the page.
- The page stays usable and refreshes as it does today.

**Conversation:**
- At the top: New conversation, and earlier conversations by first question, newest first.
- The handler's messages sit on the right, the answers on the left.
- An empty conversation greets the handler by first name, with three suggested questions.
- The answer appears in full when the turn is done, in markdown, with claim ids as links. Below it, in small print, the turn's model calls, their cost and its time.

**Cards:**
- Each card has an icon for its kind, the tool's name and main input (`get_claim CLM-1012`), and its state: a spinner with the seconds so far, done with the time it took, or refused or failed with the reason.
- Cards arrive with a short fade, and the fade is turned off under `prefers-reduced-motion`.
- Clicking a card shows what was asked and what came back, with a context answer's file and owner.
- Action cards stand out with a Marigold edge chip, not a border on one edge of the panel, which BRAND.md rules out.
- A working indicator shows below the last step.

**Confirmation:** a card with the claim, the customer, the amount and the agent's reason, and two buttons, Sign off and pay, and Cancel. While it waits, the message box says to answer it first.

**The foot:** the message box, "Ask the Copilot". Enter sends and Shift+Enter starts a new line. The box is disabled while a turn works. Below it, "Signed in as" with the handler's name.

**Polling and sign-in:**
- The sidebar polls `get_conversation` once a second while a turn works or a step is working, and not while idle.
- `api.ts` calls `auth.freshToken()` before sending a message or an answer.

**E2E:**
- A stand-in Copilot (`e2e/copilot_stand_in.py`, port 8007, `/invocations` and `/ping`) plays a scripted turn through the app with the handler's sign-in: a lookup card, an action card, a refused card, a confirmation, and after Sign off and pay, a formatted answer with a table and a claim link.
- The existing e2e tests pass with the sidebar open.

Success criteria:

- [x] vitest:
  - opening, collapsing and remembering
  - the greeting and suggestions
  - each card state and opening a card
  - the confirmation card's buttons
  - the message box disabled while working and while a confirmation waits
  - Enter and Shift+Enter
  - markdown with a table and a claim link
  - polling only while working
  - `freshToken` renewing under 20 minutes and not over
- [x] e2e `copilot.spec.ts`: the scripted turn, with every card, the confirmation and the answer, and the claim's page showing it paid. The other 17 e2e tests pass with the sidebar open. Two of their checks are now scoped to the page (`main`): "as Dana Whitfield" also matches the sidebar's "Signed in as", and the Configuration page's "no text box" now meets the sidebar's message box. The runs and scoreboard specs wait for their own run, not any earlier one, which the sidebar's extra requests had exposed as a race.
- [x] Every backend call goes through `api.ts`, and Supabase only through `auth.ts` (grep).
- [x] `npm run check` is green. Commit.

Built with three changes from the plan, kept here:
- **The types moved out.** The Copilot's types live in `copilotTypes.ts`, since `api.ts` would pass the 500-line limit. Every call stays in `api.ts`.
- **The claim linker moved.** `linkClaims` is in `format.ts`, since a component file exports only components.
- **The action cards.** They stand out with a Marigold icon and bold text.

### Phase 5: The documents, then the live checks

**Documents:**
- `docs/SPEC.md`: the Copilot, and the three success criteria.
- `docs/TECH_STACK.md`: the Copilot's part and its deployment, as the brief lists it.
- `docs/CODE_STANDARDS.md`: the Copilot as a part of its own, with the same rules.
- `docs/PROCESS.md`: `npm run dev` on 8081 too, and the runtime check.
- `docs/STATUS.md`: the build, how to run it, and the Groq-only model on Runtime.
- `docs/notes/week3_deployment.md`: 3b can now run.

**Live checks**, after one `npm run seed`, with `npm run dev` on the direct route and memory off. These run on `MODEL_NAME=openai/gpt-oss-120b`, unless you say otherwise, and I'll check Groq's limits before the dispatch.

- [x] The handover conversation, as Dana, in one conversation, trimmed as you chose (see "Live checks"):
  - "Work the queue with 10 agents and tell me what needs me."
  - "Why does CLM-… need me?"
  - "Send it back with a note"
  - "Sign off on another one", with the card
  - "Are we meeting the success criteria we agreed?"

  Every figure in the last answer is checked against the Scoreboard and the claims' pages. On Groq's free tier, the 10-agent dispatch and the whole held-out evaluation won't finish in a day (about five claims a day). I'll ask before that run and say what didn't fit.
- [x] The same conversation picked up after restarting `npm run dev`: the pause was answered by a fresh Copilot.
- [x] Signed in as Marcus, a request to sign off is declined with the reason.
- [x] The sidebar in light and dark mode, with a Playwright script (no Playwright MCP server is attached here).
- [x] The health check through `runtime/copilot.py`.
- [x] What the runs spent.
- [x] Commit.

### Phase 6: Review before handover

- [x] Review the whole diff against `docs/CODE_STANDARDS.md` and `docs/PROCESS.md`'s list. In particular, look for:
  - the sign-in reaching any state, log or step
  - a second client to the app
  - the Copilot reaching into the claim agent's internals instead of its public functions
  - hand-written machinery where LangGraph has a built-in
  - figures worked out by the model
  - instructions that script steps
- [x] Each finding and its fix, below.
- [x] `npm run check` is green with `.env` moved out of the way: 454 Python tests at 97.5% coverage, the server, context and runtime groups' imports, 73 dashboard tests and 18 end-to-end tests.
- [x] Commit.

## Review before handover

I reviewed `git diff 704cff0^` against `docs/CODE_STANDARDS.md` and the list in `docs/PROCESS.md`.

- **Dead code.** `tools.shown()` had no caller. Removed.
- **The sign-in.** It travels in the payload, the turn's arguments and `CopilotContext` (`field(repr=False)`, so a printed context never shows it). Nothing else holds it:
  - the app stores no request header, and its two log lines name the turn, not the sign-in
  - the Copilot's 400 answers leave out what the payload held
  - the tests check the database, the logs, the checkpoints and the memory for the token
- **One client to the app.** The Copilot calls the app only through `copilot/app_api.py`, which goes through `agent/api.py`'s one client with the sign-in in place of the key. The app calls the Copilot only through `copilot_service.py`, over `agent_runtime.py`'s transport.
- **The claim agent's code, through its public functions only.** The Copilot uses `routes.current`, the seven context-layer tools, `steps.files`, `harness`'s model factories, `checkpoints.saver`, `memory.store`, `readiness.prepare` and `background.in_background`.
- **Figures.** Every figure the success criteria give is worked out in `success.py`, and every card is read from the records. The live checks found the model making up a payout after a Cancel, so the confirmation's message now carries the card's amount.
- **Instructions.** They give the goal, who the Copilot works for, what it can see and do, the criteria, and how to answer, with no numbered steps. The live checks added two rules: pick a held payout when none is named, and quote a held claim's payout.
- **Kept, with the reason:**
  - Each AgentCore app has its own small "ready once, under a lock" wrapper around the shared `readiness.prepare`, since each gets ready differently (the claim agent checks its key; the Copilot reads its instructions and never fetches the key).
  - `operations.Refused` (the app's view: work not taken) and `tools.CopilotRefused` (the model's view: a tool said no) are two exceptions on purpose.
  - The step's kind lives in `tools.KINDS` beside the tools it names.

## Live checks

On 2026-12-01, after one `npm run seed` on Supabase, with `npm run dev` on the direct route and memory off, on `MODEL_NAME=openai/gpt-oss-120b` on Groq for these runs only (your OpenRouter key has a $0 limit). These were trimmed as you chose: no claim agent ran. CLM-1003 ($3,750), CLM-1010 ($1,300) and CLM-1006 ($1,450) were set up as approved over the limit through the agent's API, with `decided_by` "Live check, set up by Claude Code", so the 10-agent dispatch and the success criteria's whole held-out evaluation weren't run.

- **The health check** through `runtime/copilot.py`, with only the `runtime` group: `{"healthy": true}`.
- **"What needs me today?"** One `what_needs_a_handler` card. The answer listed the three held claims with their customers, every figure matching the records.
- **"Why does CLM-1010 need me?"** Cards for `get_claim` and `get_settings`. The answer gave the $1,300.00 payout, the $1,000.00 limit, and that Dana can sign it off.
- **"Send it back with a note…"** A `send_back_claim` action card. CLM-1010 was sent back as Dana with the Copilot's note. The claim agent couldn't resume it, since my setup gave it no thread, so it waits for the next dispatch, as the RUNTIME build intends.
- **"Sign off on another one."**
  - *First try.* The Copilot asked which one, quoting the amounts claimed. **Fixed:** the instructions now say to pick one, since the card is the confirmation, and to give a held claim's payout.
  - *The card.* Asked for CLM-1003, the turn paused on a card read from the records (Aiko Tanaka, $3,750.00, the reasons on file).
  - *After the restart.* I restarted `npm run dev`, and the fresh Copilot carried the saved pause on. Dana's Sign off and pay paid it once ($3,750.00, signed off by HND-01).
  - *Second try, after the fix.* The Copilot picked CLM-1006 itself and showed the card. Cancel paid nothing. But its answer then made up a payout of "$375.00 (after $50 deductible)" from the amount claimed. **Fixed:** the message the `confirm` node gives the model now carries the card's own amount and customer.
- **Marcus**, in a conversation of his own, asked to sign off CLM-1006. He was declined with the reason (over the $1,000.00 limit, which he can't sign off), and nothing paused.
- **The sidebar** in light and dark mode (a Playwright script, signed in as Dana, 1440 pixels wide): the greeting, the conversation picked from Earlier conversations, seven cards, the confirmation card while it waited, and no page errors besides the queue's existing 404 for "no dispatch yet". The answers' claim ids weren't links at first, because the model writes a non-breaking hyphen (`CLM‑1003`). **Fixed:** the linker accepts it, and every link points at the plain id. Checked again after the fix.
- **Spend:** 7 turns, 15 model calls, 43,286 tokens in and 1,886 out on `openai/gpt-oss-120b`, about $0.0076 at its listed price. Groq's free tier charged nothing, and with `MODEL_NAME` set the platform records such calls at no cost, as it does on the free route. One more direct call of 123 tokens checked the model name Groq reports.
- **Stopping `npm run dev`.** Stopped from a script with SIGTERM to `concurrently`, the backend's and the agent's `uvicorn --reload` workers sometimes stayed on their ports, and I cleared them. Ctrl-C in a terminal signals every process at once.

Not run: the 10-agent dispatch and the success criteria's evaluation of the whole held-out set, which need a paid Groq tier. The tests cover the success criteria with an evaluation played out through the app.
