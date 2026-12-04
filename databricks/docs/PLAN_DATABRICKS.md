# Plan: UnderCover on Databricks (Agent Bricks + Lakebase)

## Context

UnderCover runs today on AWS: the backend and dashboard on Lambda, the claim agent and the Copilot on AgentCore Runtime (with the AgentCore Gateway and Memory), sign-in on Supabase Auth, the database on Supabase, and models on Groq/OpenRouter. The student wants a second deployment on Databricks, following https://docs.databricks.com/aws/en/agents/, with the database on Lakebase. They also want a step-by-step guide so they can do the deploy themselves, explaining each Databricks doc page involved.

**Constraint from the student:** nothing outside a new top-level `databricks/` folder changes. We copy the files we need into `databricks/` and edit only the copies. The AWS build, `src/undercover/`, `docs/`, the root `pyproject.toml` and `package.json` stay exactly as they are.

**Decisions taken with the student:**
- **Sign-in:** Databricks sign-in, with Supabase dropped in the copy. Databricks Apps make every visitor sign in to the workspace and forward `X-Forwarded-Email`; the backend finds the handler by that email.
- **Models:** Databricks-served models through the AI Gateway (`system.ai.gpt-oss-120b` by default), with no API keys. Free Edition limits outbound internet, so Groq, OpenRouter and Langfuse are left out of the copy.
- **Agent hosting:** Agent Bricks (`DurableAgentServer`, deployed with `agentbricks`), one app for the claim agent (with the dispatcher and the improver) and one for the Copilot.
- **AWS-only features:** the agent's existing direct route (backend API plus context layer, no Gateway), and memory re-homed on LangGraph's `PostgresStore` in Lakebase.

**Workspace facts found this session** (`dbc-e8b58cff-5b89`, AWS us-east-2):
- Agent Bricks' managed memory, session and Runtime stores are refused ("Scale-to-zero must be enabled for this workspace tier"). `agentbricks deploy` works only through the legacy Lakebase Runtime Store switch (`agent-bricks-test/my-agent-test/scripts/deploy_scale_to_zero.py`).
- There are no Claude models. The chat models are gpt-oss-120b/20b, llama-4-maverick, llama-3.1-8b and 3.3-70b, gemma-3-12b, qwen3-next-80b and qwen35-122b.
- The app list is empty. One Lakebase project is left over: `agent-bricks-my-agent-test-runtime-store`.
- Free Edition limits from the docs: 3 apps per account, apps stop after 24 h, one Lakebase project per account with scale-to-zero, outbound internet only to trusted domains. We have already held two Lakebase projects at once, so the project limit needs checking (Phase 1).

## Target architecture: 3 Databricks Apps + 1 Lakebase project

| App | Kind | What runs | Deployed with |
|---|---|---|---|
| `undercover` | plain Databricks App | the FastAPI backend, the built dashboard at `/`, and the context layer's MCP server mounted at `/context/mcp`, in one process | `databricks sync` + `databricks apps deploy` |
| `agent-bricks-uc-agent` | Agent Bricks | the claim agent, dispatcher and improver behind `DurableAgentServer` (`POST /api/invocations`) | `agentbricks deploy uc-agent` (legacy-store script) |
| `agent-bricks-uc-copilot` | Agent Bricks | the Copilot behind `DurableAgentServer` | `agentbricks deploy uc-copilot` (legacy-store script) |

- **Lakebase project `undercover`**, default database `databricks_postgres` (as in the developer docs' examples, so there is no extra database to create), with two branches:
  - **`production`**, used by the deployed apps. Each app gets its own schema, owned by that app's service principal. A Lakebase app SP gets only `CONNECT_AND_CREATE` and owns only what it creates (developer docs, Lakebase plugin page). The schemas:
    - `undercover`, the backend SP's: the app's tables.
    - `undercover_agent`, for the claim agent and improver: `PostgresSaver` checkpoints and `PostgresStore` memory.
    - `undercover_copilot`, for the Copilot: its checkpoints and memory.
    The agents never touch the app's tables (they go through the API), so no grants across schemas are needed.
  - **`dev`**, a branch of production for the laptop. The student's role is made `databricks_superuser` with `databricks postgres create-role … membership_roles: ["DATABRICKS_SUPERUSER"]` and creates its own copies there. Never run locally against `production` before deploying: tables created by the student's user would leave the app's SP with `permission denied`.
- **Seeding** happens on the backend's own startup (its lifespan hook already runs `seed.create`), so the backend's SP creates and owns `undercover`. Workspace emails map to handlers through a deploy setting, `UNDERCOVER_HANDLER_EMAILS` (`H-001=you@example.com,…`), which the seed applies.
- **Connection budget:** a 0.5 CU compute allows about 105 direct connections. Our pools stay small (backend 4, each agent 4, each store 2), well under that.
- **Runtime Stores:** the two Agent Bricks Runtime Stores are separate Lakebase projects that `agentbricks` creates itself, through the legacy-store script. This is undocumented; the developer docs say deploy provisions the Runtime Store for you.
- **Calls between the apps:** each app calls another app's URL (`https://<app>-7474652877975675.aws.databricksapps.com`) with `Authorization: Bearer <its own service principal's OAuth token>` from `WorkspaceClient().config.authenticate()`. Each caller needs `CAN_USE` on the app it calls (app resource type `app`). The agent's key moves from `Authorization` to `X-API-Key` in both directions, because Databricks' proxy owns `Authorization`.
- **The Copilot's sign-in hand-off:** today the backend passes the handler's Supabase token and the Copilot calls back with it. In the copy, the backend mints a short-lived handover token instead: HS256 JWT with the handler's email, a 30-minute expiry and audience `undercover-copilot`, signed with `UNDERCOVER_SIGN_IN_SECRET`. The Copilot sends it back in `X-UnderCover-Sign-In`. The backend accepts a handler from that header, or else from `X-Forwarded-Email`. This keeps the rule that the sign-in lives only in the graph's context. Databricks' "user authorization" token forwarding is a Public Preview feature and is not used.

## Layout of `databricks/` (copies marked *copy*, new files marked *new*)

```
databricks/
  README.md                      new: what this folder is, a short pointer to the guide
  docs/DEPLOY_GUIDE.md           new: the step-by-step guide (outline below)
  docs/PLAN_DATABRICKS.md        new: this plan in the project's format, phases with checkboxes
  docs/STATUS.md                 new: what's deployed, URLs, how to run it
  pyproject.toml, uv.lock        new: own uv project; groups `app` (backend+context), `agent` (both agents), `dev`
  package.json, vite/ts config   new: just the dashboard's build (React, Vite, TS), own node_modules
  data/                          copy of data/ (seeding)
  src/
    on_databricks/               new shared package, in every bundle
      lakebase.py                Lakebase connection: endpoint from LAKEBASE_ENDPOINT (projects/undercover/branches/<b>/endpoints/primary), host via w.postgres.get_endpoint (checked against PGHOST when injected), user = the identity's user name (SP client id when deployed), schema from LAKEBASE_SCHEMA; OAuth token (1 h) cached and refreshed 2 min before expiry, as the AppKit Lakebase plugin does
      app_auth.py                headers for calling another Databricks App (service-principal OAuth)
    backend/                     copy of src/undercover/backend, edited:
      db.py                      Lakebase engine (SQLAlchemy `do_connect` adds the token) or SQLite; Lambda/Supabase paths removed
      auth.py                    handler from X-UnderCover-Sign-In handover token or X-Forwarded-Email; agent key via X-API-Key
      handover.py                new: mint and check the Copilot's handover token
      agent_runtime.py, copilot_service.py   POST to the Agent Bricks apps' /api/invocations; boto3 removed
      seed.py                    also applies UNDERCOVER_HANDLER_EMAILS so workspace users map to handlers
      judge.py                   judge left off (no OpenRouter); grading is skipped, scoring stays
    agent/                       copy of src/undercover/agent (incl. copilot/), edited:
      harness.py                 models via databricks_langchain.ChatDatabricks(endpoint=MODEL_NAME, use_ai_gateway=True)
      checkpoints.py             PostgresSaver on a psycopg pool whose connection class takes the Lakebase token
      memory.py, copilot/memory.py   PostgresStore in Lakebase (namespaces by customer / handler, newest first)
      api.py, improver_api.py, copilot/app_api.py, direct.py   add app_auth headers; handover header for the Copilot
      readiness.py               fetch secrets from a Databricks secret scope (DATABRICKS_SECRET_<NAME>=scope/key)
      background.py              plain thread runner (no AgentCore task registry)
      agentbricks.py, copilot/agentbricks.py   new: DurableAgentServer invoke adapters (validate op, check key, take, run in background, answer accepted/refused)
      removed in the copy: entrypoint.py, copilot/entrypoint.py, gateway.py, tracing.py (Langfuse), AgentCore deps
    context/                     copy of context/
    dashboard/                   copy of src/undercover/dashboard: Supabase sign-in removed; /api/me decides who is signed in
  apps/
    undercover/app.yaml, main.py   compose backend app + context MCP at /context/mcp; env: LAKEBASE_*, UNDERCOVER_AGENT, UNDERCOVER_COPILOT, MODEL_NAME, secrets via valueFrom
    uc-agent/agent.toml, app.yaml, runtime/main.py   Agent Bricks project (framework langgraph, server agentbricks, tracing experiment)
    uc-copilot/ (same shape)
  scripts/
    bundle.py                    assemble build/<app>/ for each app (copy code, data, dist, the right dependency group)
    deploy_scale_to_zero.py      copy of the agent-bricks-test workaround
  tests/                         copies of the backend/agent tests, adapted, plus new tests for the changed modules
```

**Not used, and why: `databricks apps init` / AppKit templates ("App with Lakebase", "AI Chat App") and AppKit's `lakebase()` plugin are TypeScript/Express, while our backend is FastAPI — we copy the plugin's rules (token cache and refresh, pool budget, PGHOST check) in Python instead. `databricks_agentkit.langgraph.checkpointer()`/`memory_tools` use the managed session/memory stores this workspace refuses, so the agents use LangGraph's own `PostgresSaver`/`PostgresStore` on our Lakebase (the "Lakebase Agent Memory" template is the reference for later semantic memory).

Built-ins used instead of hand-written code:**
- `databricks-sdk` `w.postgres.generate_database_credential` and `w.postgres.get_endpoint` for tokens and the host.
- `WorkspaceClient().config.authenticate()` for app-to-app headers.
- `databricks_langchain.ChatDatabricks` for models.
- `langgraph.checkpoint.postgres.PostgresSaver` and `langgraph.store.postgres.PostgresStore` for state and memory.
- `databricks_agentkit.DurableAgentServer` for the agent apps, with agentkit's `configure_tracing` for MLflow.
- PyJWT for the handover token.
- Apps' `valueFrom` secret resources for the backend.

## Phases (each: build, test, review the diff, check criteria, update `databricks/docs/STATUS.md`, commit)

1. **Spike: check the workspace facts the design rests on.** No product code.
   - [x] Project `undercover` can be created with scale-to-zero on, beside the Agent Bricks Runtime Stores. Done: `projects/undercover` exists with a 300 s timeout next to `agent-bricks-my-agent-test-runtime-store`, so the workspace doesn't enforce a one-project cap.
   - [x] A `dev` branch can be created, and the student is `DATABRICKS_SUPERUSER` on it. As project owner, the student already has the role, so no `create-role` was needed. An OAuth token from `generate_database_credential` connects with SSL to `databricks_postgres`, and the user can create and drop a schema there. `expire_time` is a Timestamp with `.seconds`.
   - [ ] On a throwaway app: the proxy overwrites a client-sent `X-Forwarded-Email`, so it can't be spoofed. App-to-app calls with an SP token work after a `CAN_USE` grant. Skipped at the student's request; both are checked live on the deployed apps in Phase 5.
   - [ ] An Agent Bricks app keeps custom `app.yaml` env through `agentbricks deploy`. Checked in Phase 5. `databricks postgres create-role --json '{"spec":{"identity_type":"SERVICE_PRINCIPAL","postgres_role":"<client id>","auth_method":"LAKEBASE_OAUTH_V1"}}'` is the documented route for the agents' roles, and it doesn't depend on app resources. Adding a `postgres` resource on `undercover/production` to it with `apps create-update` (keeping agentbricks' own resources in the list) survives a redeploy. If it doesn't survive, create the SP's role with `databricks postgres create-role` instead.
2. **Folder, copies and Lakebase.** Create `databricks/` with the copies, its own `pyproject.toml`, and `on_databricks/lakebase.py`. Switch `db.py` and `checkpoints.py` to Lakebase, with the schema from `LAKEBASE_SCHEMA`.
   - [x] `git status` shows changes only under `databricks/`
   - [x] `uv run pytest` in `databricks/` is green on SQLite. The token cache is unit-tested with a stub SDK: reused while fresh, refreshed within 2 minutes of expiry. Done: 429 tests, 97% coverage.
   - [x] With `LAKEBASE_ENDPOINT` on the `dev` branch, the backend's startup seeds `undercover` and maps `UNDERCOVER_HANDLER_EMAILS`. Done: 25 tables and 26 claims in `undercover` on `dev`; the student's email signs in as Dana (HND-01).
   - [x] A claim is worked locally with checkpoints in `undercover_agent` on `dev`. Done: CLM-1001 approved for $420 on gpt-oss-120b, with lookups over `/context/mcp`; its checkpoints and the customer's memory are in `undercover_agent`.
3. **Sign-in and app-to-app calls.** Write `auth.py` (forwarded email), `handover.py` and `app_auth.py`, and move the key to `X-API-Key`. Point the backend's senders at Agent Bricks `/api/invocations`, and strip Supabase from the dashboard.
   - [x] Unit tests cover the forwarded email, the handover token (valid, expired, wrong audience, wrong secret) and the agent key
   - [x] `grep -ri supabase databricks/src` finds nothing
4. **Agents on Agent Bricks.** Write `harness.py` (ChatDatabricks), the `PostgresStore` memory, the readiness secrets, the `agentbricks.py` adapters and the `apps/uc-*` projects. Remove AgentCore, the Gateway and Langfuse from the copy.
   - [x] Each agent app answers on `/api/invocations` locally, and a claim is worked end to end on gpt-oss-120b against `dev`. Run with `uvicorn --app-dir apps/uc-agent runtime.main:app` (the same `DurableAgentServer` that `agentbricks dev` starts). A Copilot turn also answered, after recalling memory and listing claims through the hand-over, with no agent key.
   - [x] `grep -ri "bedrock_agentcore\|boto3\|langfuse\|groq" databricks/src` finds nothing
5. **Bundles and deploy.** Write `scripts/bundle.py` and `apps/undercover`, and deploy all three apps, the backend first so its SP owns `undercover`. Then run the live checks.
   - [ ] All 3 apps are RUNNING, and Lakebase `production` has the three schemas, each owned by its app's SP
   - [ ] Signing in through the workspace shows the dashboard as your mapped handler
   - [ ] A dispatch works 3 claims
   - [ ] A held approval is signed off
   - [ ] A Copilot turn answers and remembers across a new conversation
   - [ ] MLflow traces appear in the bound experiments
6. **Guide and review before handover.** Finish `databricks/docs/DEPLOY_GUIDE.md` and walk through it from a clean shell. Review the whole `databricks/` diff against `docs/CODE_STANDARDS.md` and fix what the review finds.
   - [x] `npm run check` at the root is still green, proving the original build is untouched. Done after Phases 2 to 4: 454 Python, 73 dashboard and 18 end-to-end tests pass.
   - [x] The `databricks/` checks (ruff, pyright, pytest ≥80%, tsc) are green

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

## My own deployment steps (what I will run, after the code phases)

1. Delete the leftover project `agent-bricks-my-agent-test-runtime-store`, which frees the Free Edition project allowance. I'll ask before deleting.
2. Create the Lakebase project `undercover` (scale-to-zero at 300 s) and its `dev` branch, and make you `DATABRICKS_SUPERUSER` on `dev`.
3. Create the secret scope `undercover` with `UNDERCOVER_API_KEY` and `UNDERCOVER_SIGN_IN_SECRET`, generated and never printed.
4. `databricks apps create undercover`, which gives its URL and SP. Attach `postgres` (`undercover/production`), the secrets, and `UNDERCOVER_HANDLER_EMAILS` with your email as a senior handler. Bundle, sync and deploy it, so it seeds `production` as its own SP.
5. Bundle and deploy `uc-agent`, then `uc-copilot`, through `scripts/deploy_scale_to_zero.py` with `UNDERCOVER_API` set to the backend's URL. Then give each SP its `postgres` resource (or role), secret READ, and `CAN_USE` on `undercover`.
6. Set `UNDERCOVER_AGENT` and `UNDERCOVER_COPILOT` on the backend, grant it `CAN_USE` on both agent apps, and redeploy it.
7. Run the Phase 5 live checks, and record the URLs and results in `databricks/docs/STATUS.md`.
8. Commit on `feat/databricks-deployment`. Never push.

## Verification

- **Untouched original:** `git diff --stat main -- . ':!databricks'` is empty, and root `npm run check` passes.
- **Copy checks:** `uv run ruff check`, `uv run pyright`, `uv run pytest --cov` (≥80%) and `npx tsc` inside `databricks/`. Tests never call a model, Databricks or Lakebase; they use stubs and SQLite.
- **Local end-to-end:** run the backend and both agents locally against the Lakebase `dev` branch and Databricks models; one claim is decided and one Copilot turn answered.
- **Live:** the Phase 5 checklist on the deployed apps, plus `agentbricks endpoint invoke agent-bricks-uc-agent --path /api/invocations` with a `health` payload.

## Risks and open points

- **Free Edition caps.** 3 apps uses the whole allowance. The docs allow one Lakebase project, and we need `undercover` plus 2 Runtime Stores. This session already held two projects at once, but the Phase 1 spike decides.
- **Ownership.** If anything creates `production` tables as the student's user, the app SPs get `permission denied`. Local work stays on `dev`, and the backend deploys first.
- **The legacy Runtime Store switch.** It is a private CLI setting (`_USE_MANAGED_RUNTIME_STORE`) and may break with a CLI upgrade; the CLI is pinned to 0.11.0 in the guide.
- **Evaluations.** They run and are scored, but the OpenRouter judge's grading is off on Databricks.
- **Memory.** It loses AgentCore's semantic extraction. It recalls the newest saved items per customer and handler, with no semantic search.
- **Apps stop after 24 h** on Free Edition; the guide covers restarting them.
