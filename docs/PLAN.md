# Plan: the claims pilot

The pilot turns the hello-world skeleton into a working claims platform: a backend that holds UnderCover's records and enforces the payment rule, the UnderCover Agent that decides claims through the backend's API, and a dashboard where handlers watch the queue, follow the agent and sign off large payouts.

Built from `docs/SPEC.md`, within `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md` and `docs/BRAND.md`.

## Approach

**The backend is the source of truth and the guard.** Every rule that must hold "even if the agent tries" lives in the backend, not the prompt. The agent can record an approval over $1,000, but `pay_claim` refuses it until a handler has signed off. A prompt can be ignored by a model; a 409 from the API cannot.

**SQLite, seeded from `data/`.** On startup the backend creates the database if the file doesn't exist and loads the claims, policies, customers, plans, handlers, company settings and policy wording. It never reads `data/evals/`, `data/security/` or the claims manual. Nested records (a claim's items and documents, a customer's claim history, a policy's trip) are stored as JSON text columns: the pilot never queries inside them, so splitting them into tables would add code with no benefit. The database path comes from `UNDERCOVER_DB`, defaulting to `backend/undercover.db` (already ignored by git through `*.db`).

**A claim moves through four states**, matching the spec: `waiting` → `in_progress` → `awaiting_signoff` (approved over $1,000, not yet paid) → `decided`. Declines and referrals go straight to `decided`; approvals of $1,000 or less go to `decided` once paid.

**The agent works only through the API.** Its tools are thin wrappers over backend operations: read the claim, the policy (with its plan's limits), the customer and history, the policy wording; record a decision; pay. Its instructions are served by the backend from `backend/instructions.md`, so the agent and the dashboard read the same text. No tool can reach `data/` directly.

**Steps are recorded by the code, not by the model.** The agent's entry point streams the LangChain run and posts each tool call and result to the backend as a step. The model can't forget to log, and the dashboard polls the steps while the claim is in progress.

**The dashboard starts the agent through the backend.** `POST /api/claims/{id}/run` starts `agent.run` in a FastAPI background task and returns at once. The agent then calls the backend over HTTP like any other client.

**The model runs on Groq.** As in `labs/week1day2_groq.py`, the agent uses `ChatOpenAI` pointed at Groq's OpenAI-compatible endpoint (`https://api.groq.com/openai/v1`) with `GROQ_API_KEY` from `.env`, `timeout=120` and `max_retries=5`. The model is `qwen/qwen3.8-27b` unless `MODEL_NAME` is set. This replaces the skeleton's OpenRouter client; no new dependency is needed, since `langchain-openai` is already installed.

**No evaluation step in the pilot.** The pilot doesn't score the agent against the handlers' decisions: there is no eval script, no eval phase and no eval criteria. Nothing in the pilot opens `data/evals/`, and the agent never sees it.

**Also not in the pilot** (per the spec): the claims manual, sign-in, real payments and messages to customers.

## API

Every operation has an `operation_id`, a one-line docstring and no optional inputs.

| Method and path | operation_id | What it does |
|---|---|---|
| `GET /api/health` | `health` | Check that the backend is running |
| `GET /api/claims` | `list_claims` | The queue: id, customer name, type, amount claimed, status, decision |
| `GET /api/claims/{claim_id}` | `get_claim` | One claim in full, with its decision and payment |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | The agent's steps on a claim, in order |
| `GET /api/policies/{policy_id}` | `get_policy` | A policy, with its plan's limits and its add-ons |
| `GET /api/customers/{customer_id}` | `get_customer` | A customer and their claim history |
| `GET /api/policy-wording` | `get_policy_wording` | The policy wording, as Markdown |
| `GET /api/agent/instructions` | `get_agent_instructions` | The agent's instructions, as Markdown |
| `GET /api/handlers` | `list_handlers` | The claims handlers |
| `POST /api/claims/{claim_id}/run` | `run_agent` | Start the agent on a waiting claim (409 otherwise) |
| `POST /api/claims/{claim_id}/start` | `start_claim` | Mark a claim in progress |
| `POST /api/claims/{claim_id}/release` | `release_claim` | Return an undecided claim in progress to the queue, after a failed run |
| `POST /api/claims/{claim_id}/steps` | `record_step` | Add a step: `{text}` |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | `{decision, payout, reasons, policy_section}`; payout is 0 unless approved |
| `POST /api/claims/{claim_id}/pay` | `pay_claim` | `{amount}`; must equal the approved payout; 409 if over the limit without sign-off |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | `{handler_id}`; signs off and pays an approved claim waiting for sign-off |

The approval limit comes from `company.json` (`payout_approval_limit`), not a constant in code. "Paying" records a payment row with the amount, the time, and the handler who signed off if any.

## Phases

### Phase 1: Data and the read API

Build the SQLite schema, the seeding from `data/`, and the read operations: `list_claims`, `get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `list_handlers`. Pydantic models for every response. Tests run against a temporary database.

- [x] `uv run pytest backend` passes, with tests for each read operation and a 404 for an unknown id
- [x] A test checks the seeded database has 25 claims, all `waiting`, and that no seeded claim id comes from `data/evals/` (the check compares against the ids in `data/claims.json` only, without opening `data/evals/`)
- [x] `curl localhost:8000/api/claims` returns 25 claims; `curl localhost:8000/api/claims/CLM-1001` returns Maya Patel's trip delay with three items and an amount claimed of 420.0
- [x] `curl localhost:8000/api/policies/POL-2001` includes the Premium plan's limits and deductible
- [x] `curl localhost:8000/api/customers/CUS-3001` includes claim CLM-0412 in the history
- [x] `curl localhost:8000/openapi.json` shows an `operation_id` and a summary for every operation
- [x] `npm run check:python` passes

### Phase 2: The claim lifecycle and the payment rule

Add `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off_claim`, with the state rules above. This is where the $1,000 rule is enforced.

- [x] Tests cover each transition: waiting → in progress → decided for a decline, a referral and an approval of $1,000 or less once paid
- [x] A test approves $1,250.00, calls `pay_claim` with 1250 and gets 409; the claim stays `awaiting_signoff` with no payment
- [x] A test signs off that claim as HND-01; it becomes `decided` with one payment of $1,250.00 recording the handler
- [x] Tests reject: paying a declined or referred claim, paying an amount different from the approved payout, paying twice, a decision on a claim that isn't in progress, a sign-off by an unknown handler, a payout above 0 on a decline or referral
- [x] A test confirms a payout of exactly $1,000.00 pays without sign-off
- [x] `npm run check:python` passes with coverage of 80% or more

### Phase 3: The UnderCover Agent

Replace the hello-world agent. Write `backend/instructions.md` (how to read a claim, apply the wording, work out the payout with limits and deductibles, choose approve, decline or refer, and explain in two or three sentences citing the section) and serve it at `get_agent_instructions`. Tools: `get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `record_decision`, `pay_claim`, each calling the backend. `run(claim_id, thread_id)` fetches the instructions from the API, marks the claim in progress, streams the run and records each tool call as a step. Replace the skeleton's OpenRouter `model()` with the Groq client: `ChatOpenAI(model=MODEL_NAME or "qwen/qwen3.8-27b", base_url="https://api.groq.com/openai/v1", api_key=GROQ_API_KEY, timeout=120, max_retries=5)`.

- [x] Tests with a stub model and the backend's `TestClient` run a full claim: the stub reads the claim, records a decline, and the claim ends `decided` with the reasons and section stored
- [x] A stub run that approves $1,250 and then calls `pay_claim` leaves the claim `awaiting_signoff` with no payment, and the tool returns the refusal to the model as text rather than crashing the run
- [x] A test confirms each tool call appears in `list_steps` in order
- [x] A test confirms the system prompt the agent uses is the text from `get_agent_instructions`
- [x] A test confirms `model()` uses Groq's base URL and `qwen/qwen3.8-27b` by default, and the model in `MODEL_NAME` when it's set
- [x] `grep -rn "evals\|openrouter" agent/` finds nothing
- [x] `npm run check:python` passes
- [x] With `GROQ_API_KEY` in `.env`, `uv run python -c "from agent.main import run; print(run('CLM-1001', 't1'))"` against the running backend leaves CLM-1001 decided with a payout, reasons and a section (one live call, run by hand, not in the tests)

### Phase 4: Starting the agent from the backend

Add `run_agent`, which checks the claim is `waiting` and starts `agent.run` in a background task.

- [x] A test with the agent's `run` replaced by a stub confirms `run_agent` returns 202 at once and calls it with the claim id and a new thread id
- [x] A test confirms `run_agent` returns 409 for a claim that isn't waiting
- [x] `npm run check:python` passes

### Phase 5: The dashboard

Three views with a small hash router (no new dependency): the queue, a claim, and the agent's instructions. Brand fonts and colors from `docs/BRAND.md`, light and dark mode from the system setting. Status chips: Waiting in Cerulean, In progress in Marigold, Waiting for sign-off in Coral, Decided in Sea Green. Money formatted as `$1,250.00`, ids and amounts in JetBrains Mono.

- **Queue**: a table of claims with id, customer, type, amount claimed, status and decision, with counts by status at the top.
- **Claim**: the story, items, documents, policy and plan, and customer history; a "Run agent" button while waiting; the agent's steps, polled every second while in progress; the decision, payout, reasons and policy section; the payment; and, while waiting for sign-off, a handler picker and a "Sign off and pay" button.
- **Agent instructions**: the instructions rendered read only.

- [x] Added during the build: when a live run failed on Groq's rate limit, the claim was left in progress and couldn't be run again. The agent now records the error as a step and calls the new `release_claim`, which returns an undecided claim to the queue; tested in the backend and the agent
- [x] Vitest tests with a stubbed `fetch` cover each view, the status chips, money formatting, the run button, the steps list and sign-off
- [x] `npm run check:ts` passes, with 80% coverage and no `any`
- [x] In the browser with the Playwright MCP server, `npm run dev`: the queue shows 25 claims all Waiting; CLM-1001 shows its story, three items and documents; the instructions page shows the text of `backend/instructions.md`; light and dark mode both follow the brand; the layout holds at phone width
- [x] With `GROQ_API_KEY` set, running the agent on CLM-1001 from the dashboard shows steps appearing, then the decision and reasons (by hand, not in the tests)

### Phase 6: End-to-end tests and handover

Playwright runs its own backend on port 8001 with a fresh database (`UNDERCOVER_DB` set to a file deleted before the run) and its own Vite server on port 5174 proxied to it, so the tests never touch the dev database. The tests drive decisions through the API, never through a model. Replace the health test.

- [x] An e2e test lists the queue and opens a claim
- [x] An e2e test records a decline through the API and sees the decision, reasons and section on the claim page
- [x] An e2e test approves $1,250 through the API, sees the claim waiting for sign-off with no payment, signs off as a handler in the dashboard and sees it decided and paid
- [x] An e2e test opens the agent instructions page
- [x] `npm run check` passes in full
- [x] `docs/STATUS.md` describes what's built, how to run it, how to run the agent on a claim, and how to reset the database
- [x] `README.md`-level notes stay short and contain no emojis

## Decisions for you to review

1. **Steps from the code, not the model.** Reliable and free of extra tool calls; the cost is that the steps show tool calls and results, not the model's private reasoning.
2. **Referrals are `decided`.** The spec lists four states and a referral is the agent's final word on the claim; the dashboard shows the decision as Refer so handlers can pick these up.
3. **The full policy wording, not `policy_wording_short.md`.** The spec says the agent works from the policy wording, and the full text fits in a prompt.
4. **Groq in place of OpenRouter.** This follows `labs/week1day2_groq.py` and the updated `docs/TECH_STACK.md`. Groq's free tier has rate limits, so the client retries up to five times with a 120-second timeout.
