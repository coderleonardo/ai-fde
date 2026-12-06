# Status

## Built

The Databricks deployment is built, deployed and reviewed: `docs/PLAN_DATABRICKS.md`,
Phases 1 to 6, are done. The guide was walked through in a clean checkout, and the
code reviewed against `docs/CODE_STANDARDS.md`.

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
- **Not used on Databricks:** Supabase, AgentCore (Runtime, Gateway, Memory,
  credentials), Mangum, Langfuse, Groq and OpenRouter models.
- **The evaluations' judge** runs on `system.ai.llama-4-maverick` (`JUDGE_MODEL`)
  through the AI Gateway: one grade per claim, from a JSON schema, given as each
  claim is decided (4 calls at most at once, with retries on the Gateway's rate
  limit). It replaces OpenRouter's Jev.
- **Behavior changes:**
  - every configuration version runs on `MODEL_NAME`, so an improvement round can
    only improve accuracy, not cost;
  - memory recalls the newest items for a customer or handler, with no semantic
    search;
  - a claim's memory is one item, the claim and its decision together.

## Checks

On the final code (2026-12-06):

- `app/`: 294 tests, 97% coverage. `agents/uc-agent/`: 124 tests, 93%.
  `agents/uc-copilot/`: 36 tests, 92% of the Copilot's own code, with the drift
  test. Ruff and pyright are clean in all three.
- `app/dashboard/`: `npm run check` passes (Prettier, ESLint, tsc, 71 Vitest tests),
  before and after `npm run build`.
- `app/`: `databricks bundle validate` passes; the upload holds `dashboard/dist`, and
  no `.env` or tests.
- The root `npm run check` is still green (454 Python, 73 dashboard, 18 end-to-end
  tests). Outside `databricks/`, only the root README changed, to describe this
  deployment.
- Locally, from a clean checkout, against Lakebase `dev`: the app under
  `databricks apps run-local` and both agents under `agentbricks dev`; CLM-1003 was
  approved for $3,750 and held for sign-off, and the Copilot found it.

Production's claims were reset to the seed data on 2026-12-04, so none in the queue
has been handled; the evaluations since have worked copies of them.

## Run it locally

See step 5 of `docs/DEPLOY_GUIDE.md`: the app on 8001 (`databricks apps run-local`),
the claim agent on 8080 and the Copilot on 8081 (`agentbricks dev --app-port ...`).
Each folder's `.env` points at the Lakebase `dev` branch. Without
`LAKEBASE_ENDPOINT`, the app uses SQLite and the agents keep checkpoints in memory.

## Deployed (2026-12-05, workspace `<workspace>`)

| App | URL | Service principal |
|---|---|---|
| `undercover` | https://undercover-<workspace-id>.aws.databricksapps.com | `<client id>` |
| `agent-bricks-uc-agent` | https://agent-bricks-uc-agent-<workspace-id>.aws.databricksapps.com | `<client id>` |
| `agent-bricks-uc-copilot` | https://agent-bricks-uc-copilot-<workspace-id>.aws.databricksapps.com | `<client id>` |

- **Lakebase:** project `undercover`, branch `production`. The schemas `undercover`,
  `undercover_agent` and `undercover_copilot` are each owned by their app's SP. The
  agents' Runtime Stores are the projects `agent-bricks-uc-agent-runtime-store` and
  `agent-bricks-uc-copilot-runtime-store`; that makes 3 projects, the tier's limit.
- **Secrets:** scope `undercover` with `api-key`, `sign-in-secret` and
  `handler-emails`. The app reads them through its bundle resources, and the claim
  agent through a `READ` ACL.
- **Grants:** the app has `CAN_USE` on both agents (bundle), and both agents have
  `CAN_USE` on the app. Both agents' roles have `CREATE` on `databricks_postgres`.
- **Tracing:** experiments `/Shared/agentbricks_traces/uc-agent` (<experiment-id>)
  and `/Shared/agentbricks_traces/uc-copilot` (<experiment-id>), bound and attached.

### Live checks

- [x] All 3 apps are RUNNING, and each schema is owned by its app's SP.
- [x] Signing in through the workspace shows the dashboard as Dana (HND-01).
- [x] The claim agent answers a health invocation with the key, and refuses one
  without it (401).
- [x] CLM-1001 was approved for $420 end to end: app, agent, API, context tools,
  gpt-oss-120b, and memory in `undercover_agent`.
- [x] A dispatch at 3 at a time worked 19 claims to a decision or sign-off. A
  sample dispatch after an agent redeploy finished the last 4 claims, 3 of which the redeploy had stranded.
- [x] A held approval was signed off: CLM-1010, paid $1,300, signed off by HND-01.
- [x] The Copilot answered through the hand-over, and a new conversation recalled
  what the first one was told.
- [x] The judge on the AI Gateway (2026-12-06): a full evaluation of 25 claims
  graded all 25 (4 A, 6 B, 11 C, 4 F; average 1.4, accuracy 68%), at no cost. An
  improvement round's first evaluation was graded in full too (25 of 25, average
  1.28), so its rule has a grade to compare; the round was then stopped by hand.
- [ ] MLflow traces in the experiments. They don't arrive: Free Edition apps can't
  reach `us-east-2.storage.cloud.databricks.com`, where MLflow uploads trace bodies
  (the template agent's experiment is empty too). Traces are complete locally under
  `agentbricks dev`. See the guide, step 12.
- `agentbricks doctor`: 7 of 8 checks pass in both agents. The one failure is a
  missing `.agentbricks/project.toml`, which records the template `agentbricks init`
  used; these agents weren't made from a template.

### Found and fixed while deploying

- The claim agent refused every caller, because its key check ran before the key
  was fetched; an empty key would also have matched a request without one.
- The agents refused to connect, because `PGHOST` names the Runtime Store in an
  Agent Bricks app. The `PG*` settings are now ignored.
- Claims failed with `AdminShutdown` after Lakebase scaled to zero. The agents' pool
  now tests each connection before handing it out.
- The agents' roles needed `CREATE` on the database, and the scale-to-zero deploy
  script can't use `--no-wait`. Both are in the guide.
- Evaluations were never graded, so the improver rolled back every version: the
  judge called OpenRouter. It now runs on the AI Gateway. Grading all claims at the
  end of a run hit the Gateway's rate limit (429), so each claim is graded as it's
  decided.

### Day to day

Free Edition stops apps after 24 hours: `databricks apps start undercover`, and
`agentbricks deployments start agent-bricks-uc-agent` (and `-uc-copilot`). See the
guide, step 13, if one says it "has not been deployed yet" after starting.
Redeploying the claim agent ends work in progress; start a new dispatch afterwards.
