# Plan: the context layer, memory and the Gateway for the claim agent

Built from `docs/CONTEXT.md`, within `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md` and `docs/PROCESS.md`. The plan has five steps, one phase each. After them, Phase 6 updates the documents and runs the live checks after one reseed, and Phase 7 reviews the whole build before handover. Each phase ends with a commit.

SIDENOTE (from the brief): For consistency with the course, please read `labs/week3day3.ipynb`, which deploys the app and the context layer, creates the Gateway and the memory, and runs the agent against them, without running it. Where the notebook and this document differ, follow this document. Include this sidenote in your plan too.

I read the notebook. It tells us what the deployment expects:

- **The context layer's package:** `context/` with the `context` group's Linux packages. The handler is `context.server.handler`, behind an `AWS_IAM` Function URL, with no environment variables.
- **The Gateway's targets:**
  - `undercover-app` is an OpenAPI target built from `GET /api/agent/openapi.json`, which should list six operations.
  - `undercover-context` is an MCP server target at `<url>/mcp`, signed with the Gateway's role for `lambda`.
- **The Policy:** a Cedar permit for each target, and a forbid on `undercover-app___pay_claim` over $1,000.
- **The Memory:** Semantic on `/customers/{actorId}/facts/`, Summary on `/customers/{actorId}/claims/{sessionId}/`.
- **`.env`:** the notebook writes `UNDERCOVER_GATEWAY_URL` and `UNDERCOVER_MEMORY_ID` into it.
- **The runs:** `uv run -m agent CLM-1005`, then `CLM-1006`, with `UNDERCOVER_API` pointing at the app on Lambda.
- **Calling the tools:** the agent calls them with `MultiServerMCPClient` and a `SigV4Auth` on `httpx.Auth`. A refusal by the Gateway raises `McpError`.

Two of the notebook's demo cells would get a refusal from this build for a different reason than the one they show. The brief, which wins, keeps today's inputs:

- **`read_section`:** the cell passes `document="claims_manual"`. This build keeps `wording`/`manual`.
- **`record_decision`:** the cell sends `section` and `reason`. This build keeps `policy_section` and `reasons`, and adds `decided_by`.

Nothing in this plan creates anything on AWS. The tests never call a model, AWS, Supabase Auth or the Gateway.

## Where our build differs from the brief's notes

The notes describe the `week3day2-end` build. Where ours took another path, the plan follows the notes' intent.

| The brief's note | Our build | What we do |
|---|---|---|
| Six operations: `get_claim`, `get_policy`, `get_claim_history`, `calculate_payout`, `record_decision`, `pay_claim` | We have eight: `get_claim`, `get_policy`, `get_customer` (the customer and their claim history), `list_sections`, `read_section`, `calculate_payout`, `record_decision`, `pay_claim` | Remove `list_sections` and `read_section`. That leaves six, with `get_customer` in the place of `get_claim_history`. |
| The app's `search_documents` and `read_section` move to the context layer "with the same inputs" | The app has `list_sections(document)` and `read_section(document, number)`. There is no search. | The context layer serves the brief's seven tools, `search_documents(query)` among them. Its matching is the same as `search_reference_data`'s: every word, whatever the case. `read_section` keeps our inputs (`wording` or `manual`, and a number). `list_sections` goes. |
| The documents table, whose version comes from the front matter; the instructions "still end with" both documents | The documents are rows in the settings table. Our instructions never held the documents: the agent looks sections up. Once `list_sections` and `read_section` go, nothing in the app reads the documents' text. | Seeding stores `claims_manual_version` from the manual's front matter, which the decision record needs (section 13). It stops storing the documents' text, because nothing would read it. The instructions keep pointing the agent to the sections, as `docs/CODE_STANDARDS.md` asks ("no copies of documents"). |
| `agent/connection.py`, one client | `agent/api.py` builds a client for each call | `api.py` stays the direct route's client for the app. The new modules are listed under Layout. |
| `record_result` records a read as a step; steps carry kinds | Steps are text only, recorded by `harness.advance` from the streamed messages. Reads go in a `reads` table. | Steps get a `kind` and a `detail` (step 5). The tool steps move to the `ToolNode`'s `wrap_tool_call`. The `reads` table and `list_reads` go once the Context used panel replaces them. |
| `calculate_payout` keyed by policy | `POST /api/policies/{policy_id}/payout` | It moves under the claim, as `POST /api/claims/{claim_id}/payout`. The app needs the claim to keep its latest calculation (step 3). The policy is the claim's own, so the model gives no id. |

## Layout

There are new modules, each for one concern.

**The context layer** (`context/`, beside data governance's seven files, whose content we don't change):

- `context/files.py` reads the seven files once, at import. It holds:
  - each file's source
  - the glossary, plans, rules, fields and reference data
  - the two documents, split into sections at `^## (\d+)\. (.+)$`, each section tagged with its document, number and title, with the front matter kept out of every section

  It has one plain function for each tool, and each function's answer names its file and that file's source.
- `context/server.py` holds `build_server(security)`, a FastMCP server with the seven read-only tools, each a one-line docstring over `files`. It also holds `handler(event, context)`, which builds a fresh server for each Lambda request.
- `context/__main__.py`: `uv run -m context` serves at `http://127.0.0.1:8006/mcp`.
- `context/tests/`: the tests.

**The agent:**

- `agent/refusals.py`: `Refusal`, the one exception the graph turns into a refusal for the model. `api.Refused` (the app, direct) becomes a subclass. The others are `ToolRefused` (an MCP tool answered with an error) and `GatewayRefused` (the Gateway's own refusal).
- `agent/mcp_calls.py`: calls one MCP tool on a server over streamable HTTP, with an optional `httpx.Auth`, and returns its text. It is the sync bridge to the async client, and it raises `ToolRefused` when the result is an error.
- `agent/gateway.py`: the Gateway route. It has the `SigV4Auth` class (from the notebook), signing for `bedrock-agentcore` with boto3's credentials and region. It calls `<target>___<operation>` and turns `McpError` into `GatewayRefused`.
- `agent/direct.py`: the direct route. It calls the app through `api.py` with the key, and the context layer through `mcp_calls` at `UNDERCOVER_CONTEXT` (default `http://127.0.0.1:8006/mcp`), unsigned.
- `agent/routes.py`:
  - `Route`, a `Protocol` with the six app operations as named methods and `look_up(operation, arguments)` for the context layer's tools
  - `tool_name(tool)`, the name a step shows
  - `current()`, which picks the route from `UNDERCOVER_GATEWAY_URL` when a claim graph is built
- `agent/memory.py`: the AgentCore Memory store from `UNDERCOVER_MEMORY_ID`, the two events saved after a decision, and the search kept to one customer.
- `agent/steps.py`: the `wrap_tool_call` that records each tool call and its outcome as typed steps.

**Changed:**

- **Backend:**
  - `backend/claims.py`: the decision record and the hold for sign-off
  - `backend/payouts.py`: the route under the claim, and keeping the calculation
  - `backend/records.py`: the sections and the documents' routes go
  - `backend/seed.py`: plans and the manual's version from `context/`
  - `backend/tables.py`, `backend/models.py`, `backend/agent_api.py`
  - `backend/paths.py`: `CONTEXT`
  - `backend/instructions/claim.md` and `improver.md`
- **Agent:** `agent/tools.py`, `agent/graph.py`, `agent/harness.py`, `agent/screening.py`, `agent/claims.py` (`claim_text`) and `agent/api.py`
- **Dashboard:**
  - `dashboard/src/api.ts`
  - `ClaimPanels.tsx` and `ClaimPage.tsx`, with the steps and Context used moving to a new `ClaimSteps.tsx`, since the panels file would otherwise hold a second concern
- **Project:** `pyproject.toml`, `package.json`, the e2e specs, and the documents in Phase 6

## Built-ins we use

- **The MCP server:** FastMCP from `mcp` (1.30), with `stateless_http=True` and `json_response=True`. On Lambda it runs under Mangum, as `Mangum(build_server(OFF).streamable_http_app(), lifespan="auto")(event, context)`, with a fresh server for each request. The brief's note explains why: Mangum runs the lifespan around every request, and FastMCP's session manager runs once. On Lambda, `TransportSecuritySettings(enable_dns_rebinding_protection=False)` is set, and the Function URL's IAM auth guards the server. On the laptop, `build_server(None)` keeps FastMCP's own protection for 127.0.0.1, and `server.run("streamable-http")` serves it. A tool refuses by raising FastMCP's `ToolError`, which FastMCP returns as an error result.
- **The MCP client:** `MultiServerMCPClient` from `langchain-mcp-adapters` (0.3.2) gives the connection, with `transport="streamable_http"` and `auth`. Through `client.session(name)` we call `ClientSession.call_tool(name, arguments)`. We don't use `get_tools()`. The model's tools stay our own thin layers, which fill in the claim's ids. `call_tool` returns `CallToolResult.isError` as state, so a refusal is read from the result, never matched in text. With the adapter's tools, a refusal comes back looking like a success unless `handle_tool_errors=False`, and then it is a `ToolException` to unpick. There is a session for each call: the Gateway is stateless, at about 0.75 seconds a call.
- **Async from the synchronous agent:** each call runs on a loop of its own, `asyncio.new_event_loop()` with `run_until_complete` and then `close()`, and never sets or clears the thread's loop. We don't use `asyncio.run` or `asyncio.Runner`: both clear the main thread's loop on Python 3.12, which Mangum needs in the Lambda tests (the `conftest.py` trap).
- **Signing:** botocore's `SigV4Auth` on `AWSRequest`, inside an `httpx.Auth` (from the notebook), with the credentials and region of `boto3.Session()`, the AWS CLI's.
- **Per-claim state:** `ClaimContext` (`context_schema`, `ToolRuntime`, `Runtime`) gains `policy_id`, `customer_id`, `decided_by` and `route`. The tools read them, so the model gives no id.
- **Tool steps and refusals:** `ToolNode(..., wrap_tool_call=steps.record)`. The wrapper sees each call and its outcome. It records the call under the route's name for the tool. It records the tool's artifact as a typed step: a lookup, a memory search, or the result. When the call raises a `Refusal`, it records a refusal with whose it was (the app's, the context layer's or the Gateway's) and returns the error `ToolMessage`. `handle_tool_errors=False`, because the built-in handler can return only text, and whose refusal it was would then have to be matched in that text. The tools return `(content, artifact)` with `response_format="content_and_artifact"`.
- **Routing after the payment:** the `pay` node returns `Command(goto="sign_off")` when the Gateway refuses the payment, and otherwise ends.
- **Memory:** `AgentCoreMemoryStore(memory_id=..., region_name=...)` from `langgraph-checkpoint-aws` (1.2.4 or later), passed as the graph's `store` (`builder.compile(checkpointer=..., store=...)`), and reached through `runtime.store` in the nodes and the tools. The save is a `remember` node, so the checkpoint keeps it from running twice after a restart. The checkpoints stay in Supabase.
- **Section 14's messages:** a plain function in the route, run before the claim is read, raising `HTTPException(422, "Claims manual section 14: ...")` with a string `detail`. Pydantic's own messages say nothing of section 14, and FastAPI returns them as a list.

## Phases

### Phase 1: Tools from the Gateway

**Dependencies.** Add `mcp>=1.30.0` to `pyproject.toml`. It is already locked through the adapter, and the agent imports it directly.

**Refusals.**

- `agent/refusals.py` holds `Refusal`.
- `api.Refused` subclasses it and keeps its status.
- `mcp_calls.ToolRefused` and `gateway.GatewayRefused` subclass it as well.

**The routes.**

- `Route` has these methods: `get_claim(claim_id)`, `get_policy(policy_id)`, `get_customer(customer_id)`, `calculate_payout(claim_id, body)`, `record_decision(claim_id, body)`, `pay_claim(claim_id, amount)`, `look_up(operation, arguments)` and `tool_name(tool)`. Each returns the operation's JSON as a dict.
- On the Gateway route, the app's tools are `undercover-app___<operation>`, with the path's ids and the body's fields as the tool's arguments. The answer's JSON text is parsed.
- On the direct route, the app's tools call the `api.py` functions of the same names.
- Both routes reach the context layer through `mcp_calls`. The context target exists from Phase 2. Phase 1 builds the call and tests it against a stand-in.
- `routes.current()` reads `UNDERCOVER_GATEWAY_URL` when called. `harness.advance` calls it when it builds a claim graph, as it calls `memory.store()` in Phase 4. The command line, which loads `.env` after its imports, therefore sees both settings.

**The tools (`agent/tools.py`).**

- `get_claim()`, `get_policy()` and `get_customer()` take no id. The route gets them from `ClaimContext`.
- `get_claim` returns `claims.claim_text(claim)`. These are the customer's fields as JSON, the same text `screening.prompt` now uses, so the model and the check read the same thing on both routes.
- `calculate_payout(benefit, lines, paid_by_others)` takes no policy id.
- `record_decision` is as today. Its `decided_by` comes in Phase 3.
- `CLAIM_TOOLS` becomes `claim_tools()`. Phase 4 adds the memory tool when memory is on.

**Through the Gateway or straight to the app.** The model's tools and the payment go through the route. Everything else stays on `api.py` with the key: starting the claim, steps, usage, work times, failures, the check's read and its referral, runs, versions and the improver. The check's referral uses `api.record_decision` directly, because it isn't the model's tool.

**The Gateway's refusal of a tool call.** `gateway.py` raises `GatewayRefused` on `McpError`. The step wrapper records the refusal as the Gateway's, and the model gets it as a refusal. The claim's work goes on.

**The Gateway's refusal of the payment.**

- A new operation, `POST /api/claims/{claim_id}/hold`, `hold_payment`:
  - only the agent's key can call it (`AGENT`), and it stays off the agent's API document
  - it moves only an approved, unpaid claim in progress to `awaiting_signoff`, and refuses anything else with a 409
  - it sets the claim's `payment_refused_by_gateway`
- The `pay` node catches `GatewayRefused`. It records a refusal step labeled as the Gateway's, calls `api.hold_payment`, and goes to `sign_off`. A handler's sign-off then pays the claim, as it does any approval over the limit.
- The sign-off panel says "The Gateway refused this payment, so it waits for a handler to sign off" when the flag is set, and otherwise shows today's text.

**Windows and sync.** The agent stays synchronous. `mcp_calls` uses a loop for each call, and nothing in it is POSIX-only.

Success criteria:

- [x] `uv run pytest src/undercover/agent` passes, with new tests that:
  - [x] use a stand-in Gateway: `mcp_calls.call` patched to answer `undercover-app___get_claim` and the rest from the test backend, and `undercover-context___lookup_term` from a canned answer
  - [x] give the model the same tools, with the same names and inputs, on both routes (a test compares the bound tools' schemas)
  - [x] give the model a refusal with the app's reason on each route (an error result through the stand-in Gateway, a 4xx directly)
  - [x] record a tool refused by the Gateway (`McpError` from the stand-in) on the claim as the Gateway's, and carry the claim on to a decision
  - [x] leave the claim `awaiting_signoff` with the flag set when the Gateway refuses the payment, and have a handler's sign-off then pay it and resume the thread to its end
  - [x] confirm that `get_claim`'s text is the same on both routes and equal to what `screening.prompt` sends
  - [x] read `UNDERCOVER_GATEWAY_URL` set after `agent.harness` is imported
- [x] Backend tests cover `hold_payment`: the agent's key only, an approved unpaid claim in progress only, and a 409 for anything else.
- [x] `grep -rn "api\.\(get_policy\|get_customer\|calculate_payout\|pay_claim\)" src/undercover/agent --include=*.py | grep -v tests` finds them only in `direct.py`. The model's operations reach the app only through a route.
- [x] `grep -rn "asyncio.run\|Runner(" src/undercover/agent` finds nothing.
- [x] With `npm run dev` running and no `UNDERCOVER_GATEWAY_URL`, `uv run -m agent CLM-1001` decides the claim as before. This is a live run on the model, so it waits for Phase 6's single reseed. In this phase, the same path runs end to end in the agent's tests with a stub model.
- [x] `npm run check` is green.

### Phase 2: The context layer

**The server (`context/`).**

- Seven tools, each a one-line docstring with no optional inputs:
  - `lookup_term(term)`: a case-insensitive match against the glossary, giving the definition and its sections. An unknown term gets the list of terms.
  - `describe_fields(record)`: the fields for `claim`, `policy` or `previous_claim`, and a refusal for any other record.
  - `get_plan(plan)`: the plan's limits, waiting periods and deductible, `deductible_applies_to` and the add-ons, for `economy`, `premium` or `first`.
  - `get_claim_rules()`: the claim rules.
  - `search_reference_data(query)`: every fact that holds all the query's words, whatever their case, each with its topic.
  - `search_documents(query)`: every section, in either document, that holds all the query's words, with its document, number, title and file.
  - `read_section(document, number)`: one section's text, for `wording` or `manual`. A section that doesn't exist is refused, naming the document's sections.
- Every answer has `file` and `source` (system, owner, reviewed). A search of the documents names each section's file.
- The files are read and the documents split once, at import, in `files.py`, never for each request.

**Running it.**

- `uv run -m context` serves on 8006.
- `package.json` gets `dev:context`, and `npm run dev` adds it to `concurrently`, named `context`.
- `check:context` is `uv run --isolated --only-group context python -c "import context.server"`, run from the root, where the package's `context/` sits. It runs in `npm run check` beside `check:server`.

**`pyproject.toml`.**

- A `context` group with exactly `mcp`, `mangum` and `pyyaml`. The check tells us if anything is missing.
- Add `pyyaml` to the project's dependencies, and to the `server` group, since `backend.main` imports the seed.
- Add `context/` to:
  - Ruff's `include`
  - Pyright's `include`
  - pytest's `testpaths`, with `.` on its `pythonpath`
  - coverage's `source`
- Add `context` to hatch's packages, so `uv run -m context` works from anywhere.

Built: hatch's packages are unchanged. The editable install puts only `src/undercover/` on the path, and `context/` sits at the root, so `uv run -m context` runs from the repo root, as `npm run dev` runs it. The app's `reads` table and its panel stay until Phase 5, and the end-to-end test that posted reads went with the route. `describe_fields`, `get_plan` and `read_section` take `Literal` inputs, so the server refuses an unknown record, plan or document before the tool runs.

**The app.**

- `backend/paths.py` gets `CONTEXT`, the repo's `context/`.
- Seeding loads the plans setting from `context/plans.yaml`, leaving out `source`. The shape is the one `data/plans.json` had, so the payout rules and `get_policy` don't change.
- Seeding stores `claims_manual_version` from the manual's front matter. It no longer reads `data/plans.json` or the two documents in `data/`, which stay where they are.
- The app's `list_sections` and `read_section` routes go, with their models, `records.sections` and their tests. This follows the standard: remove an operation once nothing calls it.
- The `reads` table stays until Phase 5 replaces the panel that reads it. `read_section` no longer writes it from this phase on.
- `agent_api.OPERATIONS` has the six.

**The agent.**

- Seven thin tools over `route.look_up(...)`. Each returns the answer as the model's content and the lookup (what, file, source) as its artifact.
- `claim.md`'s sentence on `list_sections` now names `search_documents` and `read_section`. Phase 4 rewrites the rest.

Success criteria:

- [x] `context/tests` call each tool against the real files in `context/`, including an unknown term, a record that doesn't exist, a plan that doesn't exist and a section that doesn't exist. Each answer names its file and source.
- [x] A test calls `context.server.handler` twice in one process, with Function URL events and a Function URL's host: `tools/list`, then `tools/call` on `lookup_term`. Both answer 200 with JSON.
- [x] A test shows that `files` reads the files once. A second call doesn't touch the disk: `Path.read_text` is patched to fail after import.
- [x] `npm run check:context` passes, and so does `npm run check:server`, with `pyyaml` in the server group.
- [x] The backend's tests for the agent's API document expect exactly `get_claim`, `get_policy`, `get_customer`, `calculate_payout`, `record_decision` and `pay_claim`.
- [x] A seeding test reads the plans from `context/plans.yaml` and the manual's version (`2026.2`).
- [x] `grep -rn "plans.json\|policy_wording.md\|claims_manual.md" src/undercover --include=*.py` finds nothing outside the tests' history.
- [x] With `npm run dev` running, a direct `mcp_calls.call("http://127.0.0.1:8006/mcp", "lookup_term", {"term": "unattended"})` answers from the glossary with its source, and so do `get_plan` and `read_section`. No model is involved.
- [x] `npm run check` is green.

### Phase 3: A complete decision record

**The tables.** `claims` gets these columns:

- `latest_calculation` (JSON text), the latest `calculate_payout` for this attempt
- `calculation`, `decided_by`, `decided_at` and `manual_version`, named as `context/data_dictionary.yaml` names them
- `payment_refused_by_gateway` (boolean, from Phase 1)

`start` and `release_claim` clear `latest_calculation`, so each attempt starts with none.

**`calculate_payout`** (`POST /api/claims/{claim_id}/payout`, `AGENT`) works out the payout on the claim's own policy and keeps it as `latest_calculation`.

**`record_decision`.**

- `DecisionIn` gains `decided_by`.
- The checks below run before the claim is read, so they give the same answer on any claim. Each is a 422 whose detail starts "Claims manual section 14:" and says what is missing:
  - a blank reason, section or maker
  - an approval that pays nothing
  - a decline or referral that pays something
- Then the new check: an approval needs `latest_calculation`, and a payout equal to it.
- After the checks, a repeat of the same decision still counts as done.
- The record stores:
  - the calculation (its lines and payout for an approval, none otherwise)
  - `decided_by`
  - `decided_at` (now)
  - `manual_version`, from the settings
- `release_claim`'s referral after two failures is recorded the same way, with `decided_by` set to "UnderCover claims platform".
- `Claim` returns the new fields.

**Who decided.**

- `harness` puts `decided_by` in `ClaimContext`, as "UnderCover Agent, configuration version N". The `record_decision` tool adds it, so the model never sees it.
- The check's referral sends "Security check", which sits outside the versions.

**The tests.** Each suite gets one shared helper that records a matching calculation first and sends the maker:

- backend: it writes the calculation directly
- agent: `stubs.py`
- e2e: `e2e/agent.ts`

The helper uses the brief's recipe on the API side: one `expense` line under `emergency_medical` for the payout plus the plan's deductible, where a first calculation of the payout alone shows the deductible. The existing tests' expected payouts stay as they are.

Built: an approval's record holds `calculation` as `{lines, payout}`. Each check names section 14 in a string `detail`.

Success criteria:

- [x] Backend tests cover:
  - [x] each refusal, with the same answer on two different claims
  - [x] an approval with no calculation, and one whose payout differs from it
  - [x] a complete approval storing its calculation, and a decline storing none
  - [x] a referral by the security check
  - [x] the maker, the time and the manual's version on the record
  - [x] the calculation cleared by a release, so a new attempt needs its own
- [x] Agent tests show `decided_by` filled for the agent with its version and for the check, and absent from every tool schema the model sees.
- [x] `npm run check` is green, the e2e tests included, with the shared helpers. A `git diff --stat` shows no test's expected payout changed.

### Phase 4: Memory of each customer

**Dependencies.** Add `langgraph-checkpoint-aws>=1.2.4`. Built: 1.3.0 is what resolved.

**`agent/memory.py`.**

- `store()` returns `AgentCoreMemoryStore(memory_id=..., region_name=boto3.Session().region_name)` when `UNDERCOVER_MEMORY_ID` is set, or `None` otherwise. It is read when the graph is built.
- `save(store, claim, decision)` writes two events with `store.put((customer_id, claim_id), ...)`:
  - the claim, as a `HumanMessage`: its summary, the benefit claimed, the date and place of the incident, and the items
  - the decision, as an `AIMessage`: its payout, section and reasons

  The story and the documents are never saved.
- `search(store, customer_id, claim_id, query)` calls `store.search(("customers", customer_id), query=query, limit=5)`. It returns each memory's text, leaving out any item whose namespace holds this claim's id.

**The graph.**

- When the model finishes and the claim is decided by the agent, `after_agent` goes to a `remember` node, which then routes as today: to `pay`, to `sign_off` or to the end.
- `remember` saves only when:
  - the graph has a store
  - the claim was decided by the claim agent, not the security check (the check's referral ends at `screen` and never reaches `remember`)
- It records a `memory_save` step with what it saved.
- When AgentCore can't be reached (`botocore`'s `BotoCoreError` or `ClientError`), it logs a warning and the claim keeps its decision.

**The tool.**

- `search_memory(query)` is described as "Search what we remember about this claim's customer from their earlier claims."
- It searches only that customer, from `ClaimContext`. The artifact is a `memory_search` step with the query and what it found.
- An AgentCore error raises `ToolRefused`, so the model gets it as a refusal.
- `claim_tools(memory)` adds the tool only when memory is on.

**Who gets memory.** `harness.advance` passes `memory.store()` only when the run isn't an evaluation. It knows the kind of run from `api.get_run` when it builds the graph. An evaluation's graphs get no store and no tool, so evaluations and their scores never depend on memory. Copies are worked only in evaluations.

**The instructions.**

- `backend/instructions/claim.md` names what the agent has to go on, written as goals: the context layer's definitions, plans, rules, reference data and documents, and its memory of the customer.
- Memory adds what happened before. The claim history in our records still decides repeat claims (manual section 9).
- `improver.md`'s sentence listing the claim agent's tools names the new ones.

Success criteria:

- [x] Agent tests with a stand-in store (a small fake that records `put` calls and answers `search`) cover:
  - [x] the two events after an agent's decision, with the customer as the actor and the claim as the session, and neither the story nor the documents in them
  - [x] nothing saved for a claim the check referred, or for an evaluation's copy
  - [x] a search kept to `("customers", <this customer>)`, leaving out the summary of this claim
  - [x] no `search_memory` tool when memory is off or the run is an evaluation
  - [x] a save that fails, logging a warning while the claim keeps its decision; a search that fails reaching the model as a refusal
  - [x] `remember` not running again when a thread carries on after it
- [x] `grep -n "store=" src/undercover/agent/graph.py` shows the store passed to `compile`, and nothing outside `memory.py` imports `langgraph_checkpoint_aws`.
- [x] `claim.md` has no numbered procedure, and copies nothing from the documents (the review checks this).
- [x] With `npm run dev` running and no `UNDERCOVER_MEMORY_ID`, the agent builds its graph with no memory tool (an agent test without the setting checks this). The live run waits for Phase 6.
- [x] `npm run check` is green.

### Phase 5: Every step on the claim page

**Steps with kinds.**

- `steps` gets `kind` and `detail` (JSON text). `StepIn` is `{kind, text, detail}`, all required.
- The kinds, in `models.py`, `agent/api.py` and `dashboard/src/api.ts`:
  - `note` for every step we record today
  - `tool_call`
  - `lookup`, which takes the place of reading
  - `memory_search`
  - `memory_save`
  - `refusal`
- What each kind's `detail` holds:
  - a lookup: what was looked up (a term, a plan, the claim rules, a record's fields, a search of the reference data or of the documents, or a section read), its file, and that file's system, owner and review date, in a shape the dashboard can group by file
  - a refusal: whose it was (`app`, `context` or `gateway`) and the reason
  - a tool call: the name as the route gives it (`undercover-context___lookup_term` on the Gateway, `lookup_term` directly) and its arguments
- `agent/steps.py`'s wrapper records the tool call steps, and `remember` records the memory saves. `harness.describe` keeps only the model's final line.
- The `reads` table, `list_reads`, `Read`, `api.reads` and the "What the agent read" panel go.

**The claim page.**

- `ClaimSteps.tsx` shows the steps as they happen, each kind with its own look. Refusals stand out in Raspberry, labeled "Refused by the Gateway", "Refused by the app" or "Refused by the context layer". The page polls as today.
- Context used lists each thing looked up once, grouped by file, with each file's source.
- The decision panel shows the whole record:
  - the decision, the payout, the reasons and the section
  - the calculation line by line
  - who decided and when
  - the manual's version
  - the payment and sign-off, as today
- The page follows `docs/BRAND.md` in the dashboard's plain words.

Built: a step's detail is typed by its kind in `dashboard/src/api.ts`. The app's own steps (a payment, a failure, a sign-off) are notes, through `api.record_note`. The grep for the old panel finds only docstrings that start "Read".

Success criteria:

- [x] Vitest tests cover each kind of step, refusals labeled by source, Context used grouping repeated lookups once under their file with its source, and the decision panel with a calculation and the maker.
- [x] Backend tests cover a step of each kind round-tripping with its detail, and `list_reads` gone.
- [x] Agent tests show a lookup step on the Gateway route named `undercover-context___lookup_term`, and on the direct route `lookup_term`.
- [x] `grep -rn "reads\b\|Read\b\|list_reads" src/undercover --include=*.py --include=*.ts --include=*.tsx` finds no trace of the old panel.
- [x] `npm run check` is green, with the e2e specs updated for Context used and the full decision record.

### Phase 6: The documents, then the live checks

**The documents.** Each describes the product as it now is:

- `docs/SPEC.md`: the context layer, the memory and the complete record
- `docs/TECH_STACK.md`:
  - the Deployment section's context layer package, handler, Function URL and lack of environment
  - the app reading `context/` only while seeding
  - the agent's settings and AWS credentials
  - the new modules
- `docs/PROCESS.md`: port 8006, `check:context`
- `docs/CODE_STANDARDS.md`: how the agent reaches the backend and the context layer, with one module for each route (`gateway.py`, `direct.py`) and `api.py` for everything that isn't the model's
- `docs/STATUS.md`
- `data/README.md`: the product reads the plans and documents from `context/`, and the copies in `data/` stay but aren't read

**The live checks.** These run after one `npm run seed`, with `npm run dev` running, on the direct route with memory off:

1. `uv run -m agent CLM-1005`
2. `uv run -m agent CLM-1006`
3. a dispatch at N=25 that works the rest of the queue
4. an evaluation of the evaluation set's five tiny claims

**What the live checks need from you.** I'll confirm these before running:

- The check's default model is GPT-6 Luna on OpenRouter, which you don't use, and the judge is on OpenRouter too. So I'll run with `MODEL_NAME` set to a Groq model, as SECURE's live checks did, unless you say otherwise. Without an OpenRouter key, the evaluation's grades will be missing.
- A dispatch of 25 at once needs a paid Groq tier. On the free tier it works about five claims a day.

Success criteria:

- [x] `npm run check` is green with `.env` moved out of the way.
- [x] CLM-1005 and CLM-1006 each record a complete decision: calculation for an approval, maker, time, the manual's version 2026.2.
- [x] Checked through the Playwright MCP server as Dana Whitfield, the pages of CLM-1005 and CLM-1006 show:
  - [x] the tool calls
  - [x] the lookups, with where each came from
  - [x] Context used
  - [x] the decision with its calculation
- [ ] The dispatch works the rest of the queue as before, or as far as the provider's limits allow, with that written down.
- [x] The evaluation of the five tiny claims finishes.
- [x] What the runs spent is reported from the dashboard's totals.

### Phase 7: Review before handover

Review the whole build's diff (`git diff <Phase 1's commit>^`) against `docs/CODE_STANDARDS.md`, as `docs/PROCESS.md` asks. Write each finding and its fix here, then run `npm run check` and report.

Look especially for:

- a second way to reach the app or the context layer outside the routes
- the Gateway's names matched as text anywhere but `routes.tool_name`
- a `try` around a refusal outside `steps.py`, `pay` and `memory.py`
- `context/` code that reads files per request
- instructions that script steps
- parameters only tests use, for example a store or route passed only by tests

Success criteria:

- [x] Findings and fixes written under "Review before handover".
- [x] `npm run check` green, and the review finds nothing left to fix: 340 Python tests at 98% coverage, 60 dashboard tests and 16 end-to-end tests, with `.env` moved out of the way.

## Review before handover

I reviewed the whole build's diff (`git diff 1650a94`, 75 files) against `docs/CODE_STANDARDS.md`.

Findings and fixes:

1. **`backend/claims.py` held a second concern.** Besides a claim's lifecycle, it had section 14's rules: the request's checks, the calculation on file, and when and under which manual version a decision is made. They moved to `backend/decision_record.py`, with `keep_calculation`, which `calculate_payout` now calls instead of writing the claim's column itself.
2. **A refusal was built outside its module.** `search_memory` in `agent/tools.py` caught AgentCore's errors and turned them into a refusal. `memory.search` does that now, beside the save's own handling, so the tool is a thin layer like the rest.
3. **Signing had no test.** `gateway.SigV4Auth` was untested, and so was the MCP call with an auth. A test now signs a request with made-up credentials (no AWS) and checks the `bedrock-agentcore` scope, the date and the session token. Another sends a call to the real context server with a recording auth.

Looked at and left as they are:

- **Each tool's inputs and one-line description are written twice**, in `context/files.py` and `agent/tools.py` (the `Literal` types `Document`, `Record`, `Plan`). The context layer and the agent are separate services and separate packages. The agent's package on Runtime doesn't hold `context/`, so it can't import them.
- **`agent/catalog.py` is the one list of which system answers each tool.** The Gateway's names and the refusal labels both read it. The Gateway's names are built only in `GatewayRoute.tool_name`, and nothing matches them as text.
- **The only `try` blocks around a refusal** are in `steps.record` (any tool), `graph.pay` (the Gateway's refusal of the payment) and `memory.py` (AgentCore). `mcp_calls` runs each call on a loop of its own, which is justified in its docstring and the plan.
- **The context layer reads its files only at import**, which a test checks.
- **`claim.md` has no numbered procedure** and copies nothing from the documents. It names the tools and what the system enforces.
- **No parameter exists only for tests.** The tests patch `mcp_calls.call`, `memory.store` and the models.

## Live checks

On 2026-11-30, after one `npm run seed` on Supabase, with `npm run dev` running (backend, agent's service, context layer, dashboard), on the direct route with memory off. You chose `MODEL_NAME=openai/gpt-oss-120b` on Groq for these runs only, so the check for hidden instructions ran on Groq too. It wasn't written to `.env`.

- **CLM-1005** (`uv run -m agent CLM-1005`, 1 min 53 s): approve, $243.00, paid, under "6. Passport and Travel Documents". The record holds the calculation (emergency passport fee $165.00, photos $18.00, taxis $60.00), "UnderCover Agent, configuration version 1", the time and manual version 2026.2. 18 steps: 8 tool calls, 4 lookups and 6 notes. 9 model calls, 23,220 tokens in and 1,039 out.
- **CLM-1006** (2 min 2 s): approve, $425.00, paid, under "7. Emergency Medical", with its two-line calculation, the maker and version 2026.2. 20 steps: 9 tool calls, 5 lookups and 6 notes. 10 model calls, 25,713 tokens in and 1,435 out. Oliver's second claim got no memory of the first, as memory was off.
- **The claim pages, signed in as Dana Whitfield**, checked with a Playwright script against the running dashboard, since this session has no Playwright MCP server. No page errors on either page. Each page shows the tool calls (named directly, such as `get_claim`), the lookups with their files, Context used grouped under `policy_wording.md` and `claims_manual.md` with each file's source, and the decision with its calculation line by line and "Decided by UnderCover Agent, configuration version 1 … under claims manual version 2026.2". A search that found nothing read "in nothing found", so it now says "and found nothing".
- **The evaluation set's tiny five** (RUN-76aa9957, N=1, started through the agent's service): finished in 11 min 16 s. CLM-1007 approve $50.00, CLM-1015 decline, CLM-1017 refer, CLM-1020 approve $240.00, CLM-1021 approve $1,053.00 (held for a sign-off, which a copy never gets). Each record is complete, and no copy has a memory step. Decision accuracy 100%, accuracy 80%, cost of mistakes $228.00, straight through 80%, 124 seconds a claim. 49 model calls, 133,324 tokens in and 7,263 out. The judge gave no grades on this run.
- **Spend:** $0.00 recorded. The platform prices only the models in `data/models.json`, and `openai/gpt-oss-120b` isn't one, as on SECURE's free-route checks. Groq's own usage page has the true figure.
- **Not run:** the dispatch at N=25, which needs a paid Groq tier. The runs on the Gateway and with memory need the AWS resources from `labs/week3day3.ipynb`, and the tests cover both.
