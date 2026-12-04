# Status

## Built

The Databricks copy is built, from `docs/PLAN_DATABRICKS.md`, Phases 1 to 4. Nothing
is deployed yet; Phase 5 deploys the three apps and runs the live checks.

- **Lakebase:** project `undercover` with branches `production` and `dev`, computes
  suspending after 300 s. Each app has its own schema: `undercover` (the backend's
  tables), `undercover_agent` and `undercover_copilot` (checkpoints and memory). The
  code connects with an OAuth token per identity, cached and renewed 2 minutes before
  its hour runs out (`src/on_databricks/lakebase.py`).
- **Sign-in:** the Apps proxy's `X-Forwarded-Email`, mapped to handlers by
  `UNDERCOVER_HANDLER_EMAILS`. The Copilot acts for a handler with a 30-minute
  hand-over token that the backend signs (`src/backend/handover.py`), sent in
  `X-UnderCover-Sign-In`. The agent's key is sent in `X-API-Key`, both ways.
- **Agents:** `DurableAgentServer` adapters (`src/agent/agentbricks.py`,
  `src/agent/copilot/agentbricks.py`) that check the payload, take the work, run it on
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

- `uv run ruff check`, `uv run pyright`: clean.
- `uv run pytest --cov`: 429 tests, all green, 97% coverage. The slowest tests are the
  improver's whole rounds, at 10 to 27 s each.
- `npm run check:ts`: the dashboard's Prettier, ESLint, tsc and Vitest checks, all
  green.
- Locally against Lakebase `dev`:
  - the backend seeded the `undercover` schema;
  - the agent decided CLM-1001 on gpt-oss-120b, with checkpoints and memory in
    `undercover_agent`;
  - a Copilot turn answered through the hand-over.

## Run it locally

See step 5 of `docs/DEPLOY_GUIDE.md`: the backend on 8000, the agent on 8080, the
Copilot on 8081, the dashboard on 5173. Use `LAKEBASE_ENDPOINT` on the `dev` branch,
or leave it unset to use SQLite with checkpoints in memory.

## Deployed

Nothing yet. Phase 5 fills this in with the app URLs and the live checks.
