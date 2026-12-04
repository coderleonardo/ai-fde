# Status

## Built

The Databricks copy is built, from `docs/PLAN_DATABRICKS.md`, Phases 1 to 4b. Nothing
is deployed yet; Phase 5 deploys the three apps and runs the live checks.

- **Layout:** three projects. `app/` (the `undercover` app, run with `databricks apps
  run-local`/`deploy`), `agents/uc-agent/` and `agents/uc-copilot/` (each run with
  `agentbricks dev`/`deploy`). Shared code is copied into each, and a drift test keeps
  the copies the same.

- **Lakebase:** project `undercover` with branches `production` and `dev`, computes
  suspending after 300 s. Each app has its own schema: `undercover` (the backend's
  tables), `undercover_agent` and `undercover_copilot` (checkpoints and memory). The
  code connects with an OAuth token per identity, cached and renewed 2 minutes before
  its hour runs out (`on_databricks/lakebase.py`).
- **Sign-in:** the Apps proxy's `X-Forwarded-Email`, mapped to handlers by
  `UNDERCOVER_HANDLER_EMAILS`. The Copilot acts for a handler with a 30-minute
  hand-over token that the backend signs (`app/backend/handover.py`), sent in
  `X-UnderCover-Sign-In`. The agent's key is sent in `X-API-Key`, both ways.
- **Agents:** `DurableAgentServer` adapters (`agents/uc-agent/agent/agentbricks.py`,
  `agents/uc-copilot/agent/copilot/agentbricks.py`) that check the payload, take the work, run it on
  a background thread and answer at once. The claim agent also checks the key.
  Models are `ChatDatabricks` on `system.ai.gpt-oss-120b` through the AI Gateway.
  Memory is LangGraph's `PostgresStore` and checkpoints are its `PostgresSaver`, both
  in Lakebase.
- **Removed in the copy:** Supabase, AgentCore (Runtime, Gateway, Memory,
  credentials), Mangum, Langfuse, Groq and OpenRouter models. The OpenRouter judge is
  kept but never called, because `MODEL_NAME` is always set, so evaluations are
  scored but not graded.
- **Behavior changes:**
  - every configuration version runs on `MODEL_NAME`, so an improvement round can
    only improve accuracy, not cost;
  - memory recalls the newest items for a customer or handler, with no semantic
    search;
  - a claim's memory is one item, the claim and its decision together.

## Checks

- `app/`: 288 tests, 97% coverage. `agents/uc-agent/`: 121 tests, 93%.
  `agents/uc-copilot/`: 36 tests, 92% of the Copilot's own code, with the drift
  test. Ruff and pyright are clean in all three.
- `app/dashboard/`: `npm run check` passes (Prettier, ESLint, tsc, 71 Vitest tests),
  and `npm run build` succeeds.
- `app/`: `databricks bundle validate` passes. The sync dry run uploads
  `dashboard/dist`, and no `.env` or tests.
- Locally against Lakebase `dev`, with `databricks apps run-local` in `app/` and
  `agentbricks dev` in both agent folders:
  - the dashboard, `/api` and `/context/mcp` (7 tools) answered on
    http://localhost:8001, signed in as Dana; a second `X-Forwarded-Email` got a 401;
  - CLM-1002 was approved for $580 on gpt-oss-120b, with lookups and a memory save;
  - a Copilot turn answered through the hand-over, after recalling memory.

## Run it locally

See step 5 of `docs/DEPLOY_GUIDE.md`: the app on 8001 (`databricks apps run-local`),
the claim agent on 8080 and the Copilot on 8081 (`agentbricks dev --app-port ...`).
Each folder's `.env` points at the Lakebase `dev` branch. Without
`LAKEBASE_ENDPOINT`, the app uses SQLite and the agents keep checkpoints in memory.

## Deployed

Nothing yet. Phase 5 fills this in with the app URLs and the live checks.
