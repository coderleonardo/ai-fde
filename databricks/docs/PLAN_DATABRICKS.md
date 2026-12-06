# Plan: UnderCover on Databricks (Agent Bricks + Lakebase)

## Context

UnderCover runs today on AWS: the backend and dashboard on Lambda, the claim agent and the Copilot on AgentCore Runtime (with the AgentCore Gateway and Memory), sign-in on Supabase Auth, the database on Supabase, and models on Groq/OpenRouter. You want a second deployment on Databricks, following https://docs.databricks.com/aws/en/agents/, with the database on Lakebase. You also want a step-by-step guide so you can do the deploy yourself, explaining each Databricks doc page involved.

**Constraint:** the whole Databricks deployment lives in a new top-level `databricks/` folder, with the code it runs; the AWS deployment (`src/undercover/`, `docs/`, the root `pyproject.toml` and `package.json`) doesn't change.

**Decisions taken with you:**
- **Sign-in:** Databricks sign-in, with no Supabase on Databricks. Databricks Apps make every visitor sign in to the workspace and forward `X-Forwarded-Email`; the backend finds the handler by that email.
- **Models:** Databricks-served models through the AI Gateway (`system.ai.gpt-oss-120b` by default), with no API keys. Free Edition limits outbound internet, so Groq, OpenRouter and Langfuse aren't used on Databricks.
- **Agent hosting:** Agent Bricks (`DurableAgentServer`, deployed with `agentbricks`), one app for the claim agent (with the dispatcher and the improver) and one for the Copilot.
- **AWS-only features:** the agent's existing direct route (backend API plus context layer, no Gateway), and memory re-homed on LangGraph's `PostgresStore` in Lakebase.

**Workspace facts found this session** (`<workspace>`, AWS us-east-2):
- Agent Bricks' managed memory, session and Runtime stores are refused ("Scale-to-zero must be enabled for this workspace tier"). `agentbricks deploy` works only through the legacy Lakebase Runtime Store switch (`agent-bricks-test/my-agent-test/scripts/deploy_scale_to_zero.py`).
- There are no Claude models. The chat models are gpt-oss-120b/20b, llama-4-maverick, llama-3.1-8b and 3.3-70b, gemma-3-12b, qwen3-next-80b and qwen35-122b.
- The app list is empty. One Lakebase project is left over: `agent-bricks-my-agent-test-runtime-store`.
- Free Edition limits from the docs: 3 apps per account, apps stop after 24 h, one Lakebase project per account with scale-to-zero, outbound internet only to trusted domains. We have already held two Lakebase projects at once, so the project limit needs checking (Phase 1).

## Target architecture: 3 Databricks Apps + 1 Lakebase project

| App | Kind | What runs | Deployed with |
|---|---|---|---|
| `undercover` | plain Databricks App | the FastAPI backend, the built dashboard at `/`, and the context layer's MCP server mounted at `/context/mcp`, in one process | `databricks apps run-local` / `databricks apps deploy` (bundle in `app/databricks.yml`) |
| `agent-bricks-uc-agent` | Agent Bricks | the claim agent, dispatcher and improver behind `DurableAgentServer` (`POST /api/invocations`) | `agentbricks dev` / `agentbricks deploy uc-agent` (legacy-store script on this tier) |
| `agent-bricks-uc-copilot` | Agent Bricks | the Copilot behind `DurableAgentServer` | `agentbricks dev` / `agentbricks deploy uc-copilot` (legacy-store script on this tier) |

- **Lakebase project `undercover`**, default database `databricks_postgres` (as in the developer docs' examples, so there is no extra database to create), with two branches:
  - **`production`**, used by the deployed apps. Each app gets its own schema, owned by that app's service principal. A Lakebase app SP gets only `CONNECT_AND_CREATE` and owns only what it creates (developer docs, Lakebase plugin page). The schemas:
    - `undercover`, the backend SP's: the app's tables.
    - `undercover_agent`, for the claim agent and improver: `PostgresSaver` checkpoints and `PostgresStore` memory.
    - `undercover_copilot`, for the Copilot: its checkpoints and memory.
    The agents never touch the app's tables (they go through the API), so no grants across schemas are needed.
  - **`dev`**, a branch of production for the laptop. Your role is made `databricks_superuser` with `databricks postgres create-role … membership_roles: ["DATABRICKS_SUPERUSER"]` and creates its own copies there. Never run locally against `production` before deploying: tables created by your user would leave the app's SP with `permission denied`.
- **Seeding** happens on the backend's own startup (its lifespan hook already runs `seed.create`), so the backend's SP creates and owns `undercover`. Workspace emails map to handlers through a deploy setting, `UNDERCOVER_HANDLER_EMAILS` (`H-001=you@example.com,…`), which the seed applies.
- **Connection budget:** a 0.5 CU compute allows about 105 direct connections. Our pools stay small (backend 4, each agent 4, each store 2), well under that.
- **Runtime Stores:** the two Agent Bricks Runtime Stores are separate Lakebase projects that `agentbricks` creates itself, through the legacy-store script. This is undocumented; the developer docs say deploy provisions the Runtime Store for you.
- **Calls between the apps:** each app calls another app's URL (`https://<app>-<workspace-id>.aws.databricksapps.com`, derived from its own `DATABRICKS_APP_URL` and `DATABRICKS_APP_NAME`, so no URL is configured) with `Authorization: Bearer <its own service principal's OAuth token>` from `WorkspaceClient().config.authenticate()`. Each caller needs `CAN_USE` on the app it calls (app resource type `app`). The agent's key moves from `Authorization` to `X-API-Key` in both directions, because Databricks' proxy owns `Authorization`.
- **The Copilot's sign-in hand-off:** today the backend passes the handler's Supabase token and the Copilot calls back with it. On Databricks, the backend mints a short-lived handover token instead: HS256 JWT with the handler's email, a 30-minute expiry and audience `undercover-copilot`, signed with `UNDERCOVER_SIGN_IN_SECRET`. The Copilot sends it back in `X-UnderCover-Sign-In`. The backend accepts a handler from that header, or else from `X-Forwarded-Email`. This keeps the rule that the sign-in lives only in the graph's context. Databricks' "user authorization" token forwarding is a Public Preview feature and is not used.

## Layout of `databricks/`: one folder per agent, and the app

Agent Bricks takes one agent per project folder (the CLI docs have no multi-agent
project), so the agents and the app are separate projects. Each has its own
`pyproject.toml`, `uv.lock`, `.venv`, `app.yaml`, `.env.example` and tests.

```
databricks/
  README.md, docs/                  this plan, DEPLOY_GUIDE.md, STATUS.md
  app/                              the undercover Databricks App
    main.py                         backend + context MCP at /context/mcp in one Starlette app
    app.yaml                        production settings; secrets fetched at runtime
    databricks.yml                  the bundle: app, postgres + secret + app(CAN_USE) resources
    backend/  context/  data/       the app's code, for Databricks (Lakebase, forwarded-email sign-in, hand-over)
    dashboard/                      React/Vite, own package.json; dev proxy to run-local's 8001
    on_databricks/                  shared helpers (master copy, tested here)
  agents/uc-agent/                  Agent Bricks project: the claim agent, dispatcher, improver
    agent.toml  app.yaml  runtime/main.py  agent/  on_databricks/  scripts/deploy_scale_to_zero.py  tests/
  agents/uc-copilot/                Agent Bricks project: the Copilot
    the same shape; agent/ is the claim agent's code plus agent/copilot/
```

Shared code is copied, not packaged: `on_databricks/` into all three folders, `agent/`
and `scripts/` into both agents. `agents/uc-copilot/tests/test_shared_code.py` fails
when the copies differ.

`on_databricks/`:
- `lakebase.py`: the endpoint from `LAKEBASE_ENDPOINT`, the host from
  `w.postgres.get_endpoint` (the injected `PG*` settings are ignored, because in an agent app they are its Runtime Store's), and the identity's user name.
  The OAuth token is cached and refreshed 2 minutes before expiry.
- `workspace.py`: the workspace client.
- `app_auth.py`: headers for calling another app, and `url_of`/`address`, which find
  a sibling app's URL.
- `local.py`: under the CLI's local runner (`DATABRICKS_AUTH_TYPE=databricks-cli`),
  the folder's `.env` wins over `app.yaml`.
- `secrets.py`: `DATABRICKS_SECRET_<SETTING>=scope/key` is fetched only when the
  setting has no value.

**Not used, and why: `databricks apps init` / AppKit templates ("App with Lakebase", "AI Chat App") and AppKit's `lakebase()` plugin are TypeScript/Express, while our backend is FastAPI — we copy the plugin's rules (token cache and refresh, pool budget, PGHOST check) in Python instead. `databricks_agentkit.langgraph.checkpointer()`/`memory_tools` use the managed session/memory stores this workspace refuses, so the agents use LangGraph's own `PostgresSaver`/`PostgresStore` on our Lakebase (the "Lakebase Agent Memory" template is the reference for later semantic memory).

Built-ins used instead of hand-written code:**
- `databricks-sdk` `w.postgres.generate_database_credential` and `w.postgres.get_endpoint` for tokens and the host.
- `WorkspaceClient().config.authenticate()` for app-to-app headers.
- `databricks_langchain.ChatDatabricks` for models.
- `langgraph.checkpoint.postgres.PostgresSaver` and `langgraph.store.postgres.PostgresStore` for state and memory.
- `databricks_agentkit.DurableAgentServer` for the agent apps, with agentkit's `configure_tracing` for MLflow.
- PyJWT for the handover token.
- `databricks apps run-local` (and `agentbricks dev`, which wraps it) for local runs, and an Asset Bundle for the app's resources. `valueFrom` isn't used: `run-local` can't resolve it without every value supplied by hand.

## Phases (each: build, test, review the diff, check criteria, update `databricks/docs/STATUS.md`, commit)

1. **Spike: check the workspace facts the design rests on.** No product code.
   - [x] Project `undercover` can be created with scale-to-zero on, beside the Agent Bricks Runtime Stores. Done: `projects/undercover` exists with a 300 s timeout next to `agent-bricks-my-agent-test-runtime-store`, so the workspace doesn't enforce a one-project cap.
   - [x] A `dev` branch can be created, and you are `DATABRICKS_SUPERUSER` on it. As project owner, you already have the role, so no `create-role` was needed. An OAuth token from `generate_database_credential` connects with SSL to `databricks_postgres`, and the user can create and drop a schema there. `expire_time` is a Timestamp with `.seconds`.
   - [ ] On a throwaway app: the proxy overwrites a client-sent `X-Forwarded-Email`, so it can't be spoofed. App-to-app calls with an SP token work after a `CAN_USE` grant. Skipped at your request; both are checked live on the deployed apps in Phase 5.
   - [ ] An Agent Bricks app keeps custom `app.yaml` env through `agentbricks deploy`. Checked in Phase 5. `databricks postgres create-role --json '{"spec":{"identity_type":"SERVICE_PRINCIPAL","postgres_role":"<client id>","auth_method":"LAKEBASE_OAUTH_V1"}}'` is the documented route for the agents' roles, and it doesn't depend on app resources. Adding a `postgres` resource on `undercover/production` to it with `apps create-update` (keeping agentbricks' own resources in the list) survives a redeploy. If it doesn't survive, create the SP's role with `databricks postgres create-role` instead.
2. **Folder and Lakebase.** Create `databricks/` with the code it runs, its own `pyproject.toml`, and `on_databricks/lakebase.py`. Switch `db.py` and `checkpoints.py` to Lakebase, with the schema from `LAKEBASE_SCHEMA`.
   - [x] `git status` shows changes only under `databricks/`
   - [x] `uv run pytest` in `databricks/` is green on SQLite. The token cache is unit-tested with a stub SDK: reused while fresh, refreshed within 2 minutes of expiry. Done: 429 tests, 97% coverage.
   - [x] With `LAKEBASE_ENDPOINT` on the `dev` branch, the backend's startup seeds `undercover` and maps `UNDERCOVER_HANDLER_EMAILS`. Done: 25 tables and 26 claims in `undercover` on `dev`; your email signs in as Dana (HND-01).
   - [x] A claim is worked locally with checkpoints in `undercover_agent` on `dev`. Done: CLM-1001 approved for $420 on gpt-oss-120b, with lookups over `/context/mcp`; its checkpoints and the customer's memory are in `undercover_agent`.
3. **Sign-in and app-to-app calls.** Write `auth.py` (forwarded email), `handover.py` and `app_auth.py`, and move the key to `X-API-Key`. Point the backend's senders at Agent Bricks `/api/invocations`, and strip Supabase from the dashboard.
   - [x] Unit tests cover the forwarded email, the handover token (valid, expired, wrong audience, wrong secret) and the agent key
   - [x] `grep -ri supabase databricks/src` finds nothing
4. **Agents on Agent Bricks.** Write `harness.py` (ChatDatabricks), the `PostgresStore` memory, the readiness secrets, the `agentbricks.py` adapters and the `apps/uc-*` projects. Leave out AgentCore, the Gateway and Langfuse.
   - [x] Each agent app answers on `/api/invocations` locally, and a claim is worked end to end on gpt-oss-120b against `dev`. Run with `uvicorn --app-dir apps/uc-agent runtime.main:app` (the same `DurableAgentServer` that `agentbricks dev` starts). A Copilot turn also answered, after recalling memory and listing claims through the hand-over, with no agent key.
   - [x] `grep -ri "bedrock_agentcore\|boto3\|langfuse\|groq" databricks/src` finds nothing
5. **Deploy.** Deploy the two agents (the app's bundle grants it `CAN_USE` on them, so they must exist first), then the app. Its SP still creates and owns `undercover`, because the agents never touch it. Then run the live checks.
   - [x] All 3 apps are RUNNING, and Lakebase `production` has the three schemas, each owned by its app's SP
   - [x] Signing in through the workspace shows the dashboard as your mapped handler
   - [x] A dispatch works 3 claims. Done: 19 claims at 3 at a time; a sample after a redeploy finished the last 4, 3 of which it had stranded.
   - [x] A held approval is signed off. Done: CLM-1010, $1,300.
   - [x] A Copilot turn answers and remembers across a new conversation
   - [ ] MLflow traces appear in the bound experiments. Blocked: Free Edition apps can't reach the storage host MLflow uploads trace bodies to. Traces are complete under `agentbricks dev`.
4b. **One folder per agent.** At your request, `agentbricks dev`/`deploy` runs each agent, and the app runs with `databricks apps run-local`/`deploy`. `src/`, `apps/` and `scripts/bundle.py` became `app/`, `agents/uc-agent/` and `agents/uc-copilot/`.
   - [x] `databricks apps run-local` in `app/` serves the dashboard, `/api` and `/context/mcp` on 8001, signed in as Dana. A second `X-Forwarded-Email` gets a 401.
   - [x] `agentbricks dev --app-port 8080` in `uc-agent` and `--app-port 8081` in `uc-copilot` both start. Through the app, CLM-1002 was approved for $580 on `dev`, and a Copilot turn answered.
   - [x] Checks per project: `app` 288 tests at 97%; `uc-agent` 121 tests at 93%; `uc-copilot` 36 tests at 92% of its own code, plus the drift test. Ruff and pyright are clean. The dashboard passes 71 tests and `npm run check`.
   - [x] `databricks bundle validate` passes in `app/`, and its sync dry run uploads `dashboard/dist`, with no `.env` and no tests.
6. **Guide and review before handover.** Finish `databricks/docs/DEPLOY_GUIDE.md` and walk through it from a clean shell. Review the whole `databricks/` diff against `docs/CODE_STANDARDS.md` and fix what the review finds.
   - [x] The guide was walked through in a clean checkout of the branch. Step 5 ran as written (the app under `run-local`, both agents under `agentbricks dev`, a claim and a Copilot turn on `dev`), and every other step's commands were checked against the installed CLIs. Fixed from it: keys stored with a trailing newline (step 6), keys made with a bare `python`, Prettier checking the built dashboard, and a note on `run-local`'s proxy starting first.
   - [x] The review against `docs/CODE_STANDARDS.md` removed `/api/agent/openapi.json` (only the AgentCore Gateway read it) and AgentCore wording in docstrings. The OpenRouter judge, which never ran here, was later replaced by a judge on the AI Gateway (see Evaluations under the risks).
   - [x] `npm run check` at the root is still green, so the AWS deployment still passes its checks: 454 Python, 73 dashboard and 18 end-to-end tests pass.
   - [x] The `databricks/` checks are green on the final code: `app` 284 tests (97%), `uc-agent` 124 (93%), `uc-copilot` 36 (92%, with the drift test), ruff and pyright clean, and the dashboard's 71 tests and `npm run check`.
   - [x] The app was redeployed with the review's changes and checked live.

## The step-by-step guide (`databricks/docs/DEPLOY_GUIDE.md`) outline

Each step gives the command, what it does, and **"From the docs"**: the Databricks page or pages it follows, with a plain explanation. Pages come from docs.databricks.com and developers.databricks.com (DevHub).

0. **Concepts.**
   - [DevHub start here](https://developers.databricks.com/docs): Apps, Lakebase, Agent Bricks and templates.
   - [What is Agent Bricks?](https://developers.databricks.com/docs/agents/overview) and [Develop agents on Databricks](https://docs.databricks.com/aws/en/agents/): hosting, durable execution, memory, tools, Unity/AI Gateway, MLflow tracing.
   - [Deploy agents](https://docs.databricks.com/aws/en/agents/deploy/): framework, agent server, agent runtime.
   - [What is Databricks Apps?](https://developers.databricks.com/docs/apps/overview): URL, built-in OAuth, one SP per app.
   - [Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations): 3 apps, a 24 h stop, one Lakebase project with scale-to-zero, trusted outbound domains.
1. **Install and sign in.** `uv tool install databricks-agentbricks==0.11.0`, `databricks auth login --host … --profile …`, `agentbricks login --profile …`.
   - [Agent Bricks CLI](https://developers.databricks.com/docs/agents/cli): `agent.toml`, `init`/`dev`/`deploy`, `deployments`, the 17-character name limit.
   - [Quickstart](https://developers.databricks.com/docs/agents/quickstart).
2. **Choose models.** `agentbricks experimental models list`, then `MODEL_NAME=system.ai.gpt-oss-120b`. Explains the Unity/AI Gateway and why there are no API keys.
3. **Create Lakebase.**
   - `databricks postgres create-project undercover` with `default_endpoint_settings.suspend_timeout_duration`, then `create-branch dev`, `list-endpoints` and `create-role` (yourself as `DATABRICKS_SUPERUSER` on `dev`).
   - [What is Lakebase Postgres?](https://developers.databricks.com/docs/lakebase/overview): branching, autoscaling, scale-to-zero from 60 s to 7 days.
   - [Lakebase quickstart](https://developers.databricks.com/docs/lakebase/quickstart): create-project, list-databases, deploy before local dev.
   - [Manage computes: scale to zero](https://docs.databricks.com/aws/en/oltp/projects/manage-computes#scale-zero-config).
4. **How the code connects.** Walks through `on_databricks/lakebase.py`.
   - [Lakebase plugin](https://developers.databricks.com/docs/appkit/v0/plugins/lakebase): the rules we copied into Python (1 h tokens cached with a 2-minute refresh, `PGHOST` matching `LAKEBASE_ENDPOINT`, pool budget ~105 connections at 0.5 CU, `CONNECT_AND_CREATE` and ownership).
   - [Lakebase authentication](https://docs.databricks.com/aws/en/oltp/projects/authentication): `generate-database-credential`, SSL required, a token is checked only at login.
5. **Run it locally on the `dev` branch.** Set `LAKEBASE_ENDPOINT`, start the backend (it seeds) and the agents with `agentbricks dev`, and work one claim. This also explains why local work never touches `production` first.
6. **Secrets.** `databricks secrets create-scope undercover`, `put-secret` for `UNDERCOVER_API_KEY` and `UNDERCOVER_SIGN_IN_SECRET`, and `put-acl` for the agents' SPs.
7. **Create the backend app and its resources.**
   - `databricks apps create undercover`, then `apps create-update … resources` with `postgres` (`undercover/production`), the `secret`s and the `app` grants.
   - `app.yaml` uses `LAKEBASE_ENDPOINT` `valueFrom: postgres`.
   - [Lakebase in Apps](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/lakebase): `PGHOST`, `PGUSER` and the others, and the role named after the SP's client id.
   - [App resources](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/resources): `create-update` replaces the whole list.
   - [Apps auth](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/auth).
8. **Deploy the backend first.** `uv run scripts/bundle.py undercover`, `databricks sync …`, `databricks apps deploy undercover --source-code-path …`. Its SP seeds and owns `undercover`.
   - [Deploy an app](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/deploy).
   - [app.yaml](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/app-runtime): `command`, `env`, `valueFrom`, `health_check`.
   - [Dependencies](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/dependencies).
   - Why we don't use AppKit or `databricks apps init`: they are TypeScript, and our backend is FastAPI.
9. **Deploy the agents with Agent Bricks.** `uv run scripts/bundle.py uc-agent`, the legacy-store deploy script, `agentbricks deployments wait`, then the agent's `postgres` resource and grants. The same again for `uc-copilot`.
   - [Agent runtime](https://developers.databricks.com/docs/agents/runtime): `DurableAgentServer`, `@app.invoke`/`@app.recover`, `InvocationContext`, the Runtime Store, the SP identity.
   - [Agent Server](https://docs.databricks.com/aws/en/agents/deploy/agent-server).
   - Why the workaround: the scale-to-zero error, and the legacy Runtime Store that is outside the docs.
10. **Grant the apps to each other and to handlers.** `CAN_USE` for the SPs, handlers as workspace users, and `UNDERCOVER_HANDLER_EMAILS`.
    - [HTTP headers](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/http-headers): `X-Forwarded-Email`.
    - [Connect to an app](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/connect-local): app-to-app calls with the SP's OAuth token.
11. **Test.** Open the dashboard, run a dispatch, sign off a claim, ask the Copilot, and call `agentbricks endpoint invoke … --path /api/invocations`.
    - [Query agents](https://docs.databricks.com/aws/en/agents/query-llms): OAuth only, no PATs.
12. **Watch it.** `agentbricks deployments logs` and the MLflow traces.
    - [Agent memory and sessions](https://developers.databricks.com/docs/agents/memory): the managed stores and `databricks_agentkit.langgraph.checkpointer()`, and why we use our own Lakebase schemas on this tier (the "Lakebase Agent Memory" template is the path to semantic memory later).
13. **Day-2 operations.** Apps stop after 24 h (`databricks apps start …`, `agentbricks deployments start …`). Redeploys. Tearing it all down (`apps delete`, `agentbricks deployments delete`, `postgres delete-project`).

## My own deployment steps (what I will run, after the code phases; not yet approved)

1. Create the secret scope `undercover` with `api-key`, `sign-in-secret` and
   `handler-emails` (your email as HND-01). The keys are generated and never printed.
2. In `agents/uc-agent` and `agents/uc-copilot`, deploy through
   `scripts/deploy_scale_to_zero.py`, then run `agentbricks deployments wait`.
   Create each SP's Postgres role on `production`, and give the claim agent `READ`
   on the scope.
3. In `app/`, build the dashboard, then run `databricks apps deploy`. It creates
   `undercover` with its resources, starts it, and the app seeds `production` as its
   own SP.
4. Grant both agents' SPs `CAN_USE` on `undercover`.
5. Run the Phase 5 live checks, and record the URLs and results in
   `databricks/docs/STATUS.md`.
6. Commit on `feat/databricks-deployment`. Never push.

## Verification

- **The AWS deployment still passes:** `git diff --stat main -- . ':!databricks'` is empty, and root `npm run check` passes.
- **`databricks/` checks:** `uv run ruff check`, `uv run pyright` and `uv run pytest --cov` (≥80%) in each of `app/`, `agents/uc-agent/` and `agents/uc-copilot/`, and `npm run check` in `app/dashboard/`. Tests never call a model, Databricks or Lakebase; they use stubs and SQLite.
- **Local end-to-end:** `databricks apps run-local` in `app/` and `agentbricks dev` in each agent folder, against the Lakebase `dev` branch and Databricks models. One claim is decided and one Copilot turn answered.
- **Live:** the Phase 5 checklist on the deployed apps, plus `agentbricks endpoint invoke agent-bricks-uc-agent --path /api/invocations` with a `health` payload.

## Risks and open points

- **Free Edition caps.** 3 apps uses the whole allowance. The docs allow one Lakebase project, and we need `undercover` plus 2 Runtime Stores. This session already held two projects at once, but the Phase 1 spike decides.
- **Ownership.** If anything creates `production` tables as your user, the app SPs get `permission denied`. Local work stays on `dev`, and only the app creates `undercover`.
- **The legacy Runtime Store switch.** It is a private CLI setting (`_USE_MANAGED_RUNTIME_STORE`) and may break with a CLI upgrade; the CLI is pinned to 0.11.0 in the guide.
- **Evaluations.** Resolved: the judge runs on a Databricks-served model through the AI Gateway (`JUDGE_MODEL`, `system.ai.llama-4-maverick`), one grade per claim, so evaluations are graded and the improver's rule can keep a version.
- **Memory.** It loses AgentCore's semantic extraction. It recalls the newest saved items per customer and handler, with no semantic search.
- **Apps stop after 24 h** on Free Edition; the guide covers restarting them.
- **Copied code drifts.** A fix made in one folder's copy and not the others. The drift test in `uc-copilot` catches it.
