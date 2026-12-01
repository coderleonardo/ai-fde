# Code standards

1. Keep it simple, do not overcomplicate. Simple means easy to read and change, not everything in one file.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.
7. Code is done when a reviewer would pass the diff, not when the checks are green.

## Structure

- One module per concern, named for it. Split a file when it holds a second concern, not when it gets long.
- A module uses another only through its public functions. No reaching into another module's internals, and no circular imports.
- No values that only tests use in production code: no parameters, hooks or flags that exist only for tests. Tests patch the one function that reaches outside, such as the model or the HTTP client.

## External services

- Each external service, such as the backend or a model provider, is called from one module. The app reaches the agent only through `src/undercover/backend/agent_runtime.py`, on the laptop or on AgentCore Runtime, by way of the named operations in `src/undercover/backend/agent_service.py`. Its base URL is in one place and comes from the environment, with a local default.
- No path strings or HTTP calls anywhere else. Callers use named functions, such as `api.get_claim(claim_id)`.
- Errors are exceptions, not strings to check. No `reply.startswith("Refused")`.
- The same setting has the same name everywhere. For example, the backend's address is `UNDERCOVER_API` for both the dashboard and the agent.

## The agent

- The harness (building the claim agent, running it) is separate from the business rules, the tools and the dispatcher. `src/undercover/agent/harness.py` holds no claim rules, `src/undercover/agent/claims.py` holds UnderCover's rules, `src/undercover/agent/tools.py` holds every tool, each a thin layer over a route that fills in the claim's ids, `src/undercover/agent/routes.py` chooses the route when a claim graph is built: `src/undercover/agent/gateway.py` for the AgentCore Gateway (signed with SigV4) or `src/undercover/agent/direct.py` for the app and the context layer directly, both calling MCP tools only through `src/undercover/agent/mcp_calls.py`. The model's tools and the payment go only through a route; `src/undercover/agent/api.py` holds every other backend call the claim agent and the service make (and the direct route's), `src/undercover/agent/memory.py` holds every call to AgentCore Memory, `src/undercover/agent/steps.py` records the steps, `src/undercover/agent/dispatcher.py` chooses the claims and works them N at a time, with no model, reaching the claim agent only through `harness.work_in_run`, `src/undercover/agent/entrypoint.py` is the AgentCore app and holds no work of its own, `src/undercover/agent/operations.py` checks each payload and names the work it starts, `src/undercover/agent/readiness.py` gets the agent ready on its first request (nothing happens at import), `src/undercover/agent/heartbeat.py` tells the app the work goes on, and `src/undercover/agent/improver.py` is the improver, whose backend calls are in `src/undercover/agent/improver_api.py`, so the claim agent's client never reaches the scores, the rounds or the handlers' decisions. A recipe is data the improver follows, so it may be a list of steps; the instructions around it follow the rules below.
- Use the framework's own features before writing your own. For LangChain 1.x:
  - pass per-run state with `create_agent(..., context_schema=...)` and tools that take `runtime: ToolRuntime[...]`, never closures over ids
  - use the framework's own retries, call limits and error handling, not loops and `try` blocks around `invoke`: in a LangGraph graph, a node's `RetryPolicy` (with `retry_on`) and `error_handler`, `Send` and `Command` for routing, and `max_concurrency` for how many run at once; in a `create_agent`, middleware such as `ModelRetryMiddleware` and `ToolErrorMiddleware`
- Never match on another service's message text. Read its state instead.

## The Copilot

- `src/undercover/agent/copilot/` is a part of its own, with the same rules as the claim agent: `graph.py` the loop, `tools.py` every tool as a thin layer, `app_api.py` every call to the app (with the handler's sign-in, never the key), `cards.py` the steps, `turns.py` running a turn, `memory.py` the handler's memory, `success.py` the success criteria, `waiting.py` the wait for a run, `entrypoint.py` and `operations.py` its AgentCore app. It reaches the claim agent's code only through its public functions (`routes.current`, the context layer's tools, `checkpoints.saver`, `memory.store`, `readiness.prepare`).
- The sign-in lives in the graph's context and in the work's arguments only: never in the state, the config, a step, the memory or a log.
- Figures in an answer come from tools that work them out in code, never from the model.

## Agent instructions

- An agent's instructions give it a goal, the rules that bind it and where to find what it needs. Leave the steps to the agent, as you would with a capable new colleague.
- No numbered procedures, and no copies of documents the agent can look up. Point to the section instead.
- Keep what the agent can't find elsewhere: what a good result looks like, what the system enforces, and what the output must contain.

## The backend

- Routes go in FastAPI routers, one module per resource. `src/undercover/backend/main.py` only builds the app.
- A route never calls another route. Shared work is a plain function that both call.
- No SQL built from strings, except for fixed table and column names.
- Remove an operation, and its tests, once nothing calls it.

## The dashboard

- Every backend call goes through `src/undercover/dashboard/src/api.ts`, and Supabase Auth only through `src/undercover/dashboard/src/auth.ts`.
