# UnderCover on Databricks

UnderCover deployed on Databricks. The handlers' dashboard and the backend run as a
Databricks App, the claim agent and the Copilot run on Agent Bricks, every table,
checkpoint and memory lives in Lakebase Postgres, the models come through the AI
Gateway, and traces go to MLflow. The AWS deployment is documented with the project,
in [docs/TECH_STACK.md, Deployment](../docs/TECH_STACK.md#deployment).

- **Deploy it yourself:** [docs/DEPLOY_GUIDE.md](docs/DEPLOY_GUIDE.md), step by step,
  with the Databricks docs behind each step.
- **The plan and its checks:** [docs/PLAN_DATABRICKS.md](docs/PLAN_DATABRICKS.md).
- **What's built and deployed now:** [docs/STATUS.md](docs/STATUS.md).

How the apps, the agents and Lakebase connect: the diagrams at the top of the guide.

## What it looks like

The claims queue, deployed on Databricks: a dispatch running with 10 claim agents, and
the Copilot beside it.

![The claims queue with a dispatch running and the Copilot open](docs/images/queue.png)

A claim the agent decided, with its payout, the context it used and the policy, while
the Copilot lists what needs the handler's sign-off.

![Claim CLM-1003, approved, next to the Copilot's list of what needs attention](docs/images/claim.png)

## Layout

Agents and the app are separate projects, each run with its own tool. Agent Bricks
takes one agent per folder.

| Folder | What it is | Run locally | Deploy |
|---|---|---|---|
| `app/` | the `undercover` app: the FastAPI backend, the dashboard (`dashboard/`), and the context layer's MCP server at `/context/mcp` | `databricks apps run-local` (http://localhost:8001) | `databricks apps deploy` (bundle: `databricks.yml`) |
| `agents/uc-agent/` | the claim agent, dispatcher and improver behind `DurableAgentServer` | `agentbricks dev --app-port 8080` | `agentbricks deploy uc-agent` |
| `agents/uc-copilot/` | the Copilot behind `DurableAgentServer` | `agentbricks dev --app-port 8081` | `agentbricks deploy uc-copilot` |

Each folder has an `app.yaml` (deployed settings) and a `.env.example`: copy it to
`.env` for the laptop's settings, which win over `app.yaml` only in local runs.
`on_databricks/` (Lakebase, the workspace, app-to-app calls, local settings, secrets)
is copied into all three folders, and `agent/` into both agents.
`agents/uc-copilot/tests/test_shared_code.py` fails if the copies drift apart.

On a workspace that requires Lakebase scale to zero, deploy each agent with its
`scripts/deploy_scale_to_zero.py` instead (guide, step 8).

## Checks

In each of `app/`, `agents/uc-agent/` and `agents/uc-copilot/`:

```bash
uv sync
uv run ruff check && uv run pyright && uv run pytest --cov
```

In `app/dashboard/`: `npm install && npm run check`.

The tests never call a model, Databricks or Lakebase; a fixture in each project's
tests fails any test that tries.
