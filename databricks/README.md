# UnderCover on Databricks

A copy of UnderCover that runs on Databricks instead of AWS. The handlers' dashboard and
the backend run as a Databricks App, the claim agent and the Copilot run on Agent
Bricks, and every table, checkpoint and memory lives in Lakebase Postgres. Everything
here is a copy, edited for Databricks; the AWS build in `../src/undercover/` is
untouched.

- **Deploy it yourself:** [docs/DEPLOY_GUIDE.md](docs/DEPLOY_GUIDE.md), step by step,
  with the Databricks docs behind each step.
- **The plan and its checks:** [docs/PLAN_DATABRICKS.md](docs/PLAN_DATABRICKS.md).
- **What's built and deployed now:** [docs/STATUS.md](docs/STATUS.md).

## Layout

| Path | What it is |
|---|---|
| `src/backend/` | the FastAPI backend, signing handlers in from the Apps proxy's `X-Forwarded-Email` |
| `src/agent/` | the claim agent, dispatcher, improver and Copilot, with `agentbricks.py` adapters for `DurableAgentServer` |
| `src/context/` | the context layer's MCP server, served by the backend's app at `/context/mcp` |
| `src/dashboard/` | the React dashboard, with Supabase sign-in removed |
| `src/on_databricks/` | shared code: Lakebase connections with OAuth tokens, the workspace client, headers for app-to-app calls |
| `apps/undercover/` | the backend's Databricks App: `main.py` (backend + MCP in one process) and `app.yaml` |
| `apps/uc-agent/`, `apps/uc-copilot/` | the two Agent Bricks projects: `agent.toml`, `app.yaml`, `runtime/main.py` |
| `scripts/bundle.py` | assembles one app's deployable folder in `build/` |
| `scripts/deploy_scale_to_zero.py` | `agentbricks deploy` on tiers that require Lakebase scale-to-zero |
| `data/` | the seed data, copied |

## Checks

```bash
uv sync && npm install
uv run ruff check && uv run pyright && uv run pytest --cov
npm run check:ts
```

The tests never call a model, Databricks or Lakebase; a fixture in `src/conftest.py`
fails any test that tries.
