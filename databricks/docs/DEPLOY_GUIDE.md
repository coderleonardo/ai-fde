# Deploying UnderCover on Databricks, step by step

This guide deploys the copy of UnderCover in `databricks/` to a Databricks workspace:
the backend and dashboard as a Databricks App, the claim agent and the Copilot as two
Agent Bricks apps, and every table, checkpoint and memory in Lakebase Postgres. Each
step gives the commands, what they do, and **From the docs**: the Databricks pages the
step follows, with what they say that matters here.

Nothing outside `databricks/` is touched; the AWS build in `src/undercover/` stays as
it was.

> Commands below use `P` for your Databricks CLI profile name and run from
> `databricks/` unless a step says otherwise. Set it once per shell:
> `export P=<your-profile>`.

## What you end up with

| App | What runs in it | How it's deployed |
|---|---|---|
| `undercover` | the FastAPI backend, the built dashboard at `/`, and the context layer's MCP server at `/context/mcp` | `databricks sync` + `databricks apps deploy` |
| `agent-bricks-uc-agent` | the claim agent, the dispatcher and the improver, behind `DurableAgentServer` | `agentbricks deploy uc-agent` |
| `agent-bricks-uc-copilot` | the Copilot, behind `DurableAgentServer` | `agentbricks deploy uc-copilot` |

One Lakebase project, `undercover`, has a `production` branch for the apps and a `dev`
branch for your laptop. Each app owns a schema of its own in `production`:
`undercover` (the app's tables), `undercover_agent` and `undercover_copilot` (each
agent's checkpoints and memory).

```
 browser ──► [Databricks proxy: sign-in] ──► undercover app ──► Lakebase: undercover
                                              │      ▲
                     X-API-Key + SP token     ▼      │ API calls + /context/mcp
                                    agent-bricks-uc-agent ──► Lakebase: undercover_agent
                                    agent-bricks-uc-copilot ─► Lakebase: undercover_copilot
                                              │
                                              ▼
                               AI Gateway: system.ai.gpt-oss-120b
```

---

## Step 0. The ideas behind it

Read these once; every later step refers back to them.

**From the docs**

- [Databricks developer docs: start here](https://developers.databricks.com/docs).
  Databricks groups what we use into three building blocks: **Apps** (your web app,
  hosted and signed in for you), **Lakebase** (managed Postgres) and **Agent Bricks**
  (hosting for agents). Templates exist for each; we don't use them, because our
  backend is Python and the templates are TypeScript (see step 8).
- [What is Agent Bricks?](https://developers.databricks.com/docs/agents/overview) and
  [Develop agents on Databricks](https://docs.databricks.com/aws/en/agents/). An agent
  on Databricks is your own code (LangGraph here) in a Databricks App, run by a
  *durable* server. Every request is an *invocation* with an id, saved before the
  agent runs, so a crash can be noticed and handled. Models are called through the
  workspace's **AI Gateway**, as the app's own identity, so no API keys are needed.
  Traces go to **MLflow**.
- [Deploy agents](https://docs.databricks.com/aws/en/agents/deploy/). Three layers:
  the *framework* (LangGraph), the *agent server* (`DurableAgentServer` from
  `databricks-agentkit`, which turns HTTP requests into invocations), and the *agent
  runtime* (the app, its Runtime Store and its identity).
- [What is Databricks Apps?](https://developers.databricks.com/docs/apps/overview).
  Each app gets a URL, sits behind a proxy that signs visitors in with their
  workspace account, and runs as its own **service principal** (SP), a machine
  identity that is granted only what the app needs.
- [Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations).
  If your workspace is Free Edition: 3 apps per account (we use all 3), apps stop
  after 24 hours, Lakebase computes must scale to zero, and outbound internet goes
  only to trusted domains. That last limit is why the models come from Databricks,
  not Groq or OpenRouter.

**What changed from the AWS build, and why**

| AWS build | Databricks copy | Why |
|---|---|---|
| Supabase sign-in | the Apps proxy's `X-Forwarded-Email` | every app visitor is already signed in to the workspace |
| Supabase Postgres | Lakebase, one schema per app | managed Postgres in the workspace, reached with OAuth tokens |
| AgentCore Runtime | Agent Bricks (`DurableAgentServer`) | Databricks' hosting for agents |
| AgentCore Memory | LangGraph's `PostgresStore` in Lakebase | the managed memory store is refused on this tier (step 9) |
| AgentCore Gateway | the direct route: API with its key, MCP at `/context/mcp` | the agents call the app straight through the proxy |
| Groq / OpenRouter | `system.ai.gpt-oss-120b` through the AI Gateway | no keys, and allowed on Free Edition |
| Langfuse | MLflow tracing | built in to Agent Bricks |
| The handler's Supabase token passed to the Copilot | a 30-minute hand-over token the app signs | the proxy names the Copilot's app as the caller, so the app needs its own proof of which handler the Copilot works for |

---

## Step 1. Install the tools and sign in

```bash
uv tool install databricks-agentbricks==0.11.0   # the Agent Bricks CLI, pinned (step 9 says why)
databricks --version                              # the Databricks CLI, v1.30 or later
databricks auth login --host https://<workspace>.cloud.databricks.com --profile "$P"
agentbricks login --profile "$P"
```

`databricks auth login` opens a browser, signs you in with OAuth, and saves the
profile in `~/.databrickscfg`. `agentbricks login` saves the same profile as the
Agent Bricks CLI's default.

**From the docs**

- [Agent Bricks CLI](https://developers.databricks.com/docs/agents/cli).
  `agentbricks` reads and writes `agent.toml` (the project's name, framework and
  tracing), runs an agent locally (`dev`), deploys it (`deploy`), and manages
  deployments (`deployments wait/logs/start/delete`). A deployment name can be at
  most 17 characters, because the app is called `agent-bricks-<name>` and app names
  stop at 30.
- [Quickstart](https://developers.databricks.com/docs/agents/quickstart). The
  `init → dev → deploy` loop this guide follows, on our own code instead of a
  template.

---

## Step 2. Choose the model

```bash
agentbricks experimental models list --profile "$P"
```

This lists the chat models your workspace serves. We use `system.ai.gpt-oss-120b`
everywhere: the claim agent, the check for hidden instructions, the improver and the
Copilot. `MODEL_NAME` in each `app.yaml` selects it.

In code (`src/agent/harness.py`), every model is
`ChatDatabricks(endpoint=MODEL_NAME, use_ai_gateway=True, workspace_client=...)`. It
calls the model as whoever runs the code (you on the laptop, the app's SP once
deployed), so there's no key to store. Each configuration version still names a
model, but on Databricks every version runs on `MODEL_NAME`. The evaluation judge is
left off for the same reason (it was an OpenRouter model); evaluations are still
scored, just not graded.

**From the docs**

- [What is Agent Bricks?](https://developers.databricks.com/docs/agents/overview),
  *AI Gateway*: one place where the workspace serves models, logs their use and
  enforces limits. An app's SP can call `system.ai.*` models without extra grants.

---

## Step 3. Create the Lakebase project and a `dev` branch

```bash
# The project, with computes that suspend after 5 idle minutes (scale to zero)
databricks --profile "$P" postgres create-project undercover --json \
  '{"spec":{"display_name":"UnderCover","default_endpoint_settings":{"suspend_timeout_duration":"300s"}}}'

# A dev branch: a copy-on-write copy of production, for your laptop
databricks --profile "$P" postgres create-branch projects/undercover dev --json \
  '{"spec":{"source_branch":"projects/undercover/branches/production","no_expiry":true}}'

# Each branch has one compute, "primary"; these are the endpoints the code connects to
databricks --profile "$P" postgres list-endpoints projects/undercover/branches/production
databricks --profile "$P" postgres list-endpoints projects/undercover/branches/dev

# The database the apps use (its "name" is needed in step 7)
databricks --profile "$P" postgres list-databases projects/undercover/branches/production
```

As the project's owner you are already a `databricks_superuser` on every branch,
so you can create schemas on `dev`. Someone else working on `dev` needs a role:
`databricks postgres create-role projects/undercover/branches/dev --json
'{"spec":{"postgres_role":"<their email>","identity_type":"USER","membership_roles":["DATABRICKS_SUPERUSER"]}}'`.

**Never run the app on your laptop against `production`.** Tables are owned by
whoever creates them. If your user creates the `undercover` tables, the deployed
app's SP gets `permission denied`. Let the app create its own tables (step 8).

**From the docs**

- [What is Lakebase Postgres?](https://developers.databricks.com/docs/lakebase/overview).
  Lakebase is Postgres run by Databricks, with compute separate from storage. Two
  ideas matter here. **Branches** are instant copy-on-write copies of a database,
  like git branches, so `dev` costs nothing until it changes. **Scale to zero**
  suspends an idle compute and wakes it on the next connection, from 60 s to 7 days
  of idleness.
- [Lakebase quickstart](https://developers.databricks.com/docs/lakebase/quickstart).
  `create-project`, `list-databases`, and the advice to deploy before developing
  locally, which our ownership rule above follows.
- [Manage computes: scale to zero](https://docs.databricks.com/aws/en/oltp/projects/manage-computes#scale-zero-config).
  `suspend_timeout_duration` sets the idle time. Some tiers require scale to zero on
  every compute, which matters in step 9.

---

## Step 4. How the code connects to Lakebase

There's nothing to run in this step. It explains `src/on_databricks/lakebase.py`, which
every app uses.

- `LAKEBASE_ENDPOINT` names the compute,
  `projects/undercover/branches/<branch>/endpoints/primary`. Without it, the backend
  uses a SQLite file and the agents keep checkpoints in memory, which is how the
  tests run.
- The host comes from `w.postgres.get_endpoint(...)`. When the app has a `postgres`
  resource, Databricks also sets `PGHOST`; the code checks that the two agree, so an
  app never quietly talks to the wrong branch.
- The user is the identity's own name: your email on the laptop, the SP's client id
  once deployed.
- The password is an OAuth token from `w.postgres.generate_database_credential(...)`.
  A token lasts an hour and is checked only when a connection opens, so the code
  caches it and gets a new one 2 minutes before it runs out. The backend's
  SQLAlchemy engine adds the current token as each connection opens (a `do_connect`
  event). The agents' psycopg pool does the same through a connection class.
- SSL is required (`sslmode=require`). Each app sets `search_path` to its own schema
  (`LAKEBASE_SCHEMA`) and creates that schema if it's missing.
- Pools stay small: 4 connections per app. A 0.5 CU compute allows about 105.

**From the docs**

- [Lakebase plugin (AppKit)](https://developers.databricks.com/docs/appkit/v0/plugins/lakebase).
  This is the TypeScript version of the same rules, which we copied into Python:
  - cache the 1-hour token and renew it early;
  - check `PGHOST` against the endpoint;
  - keep pools inside the compute's connection budget;
  - an app's SP gets `CONNECT_AND_CREATE` and owns only what it creates.
- [Lakebase authentication](https://docs.databricks.com/aws/en/oltp/projects/authentication).
  OAuth tokens as Postgres passwords, generated per identity, with SSL required.

---

## Step 5. Run it on your laptop, on the `dev` branch

```bash
uv sync                 # Python: backend, agents, tests
npm install             # the dashboard

cat > .env <<'EOF'
DATABRICKS_CONFIG_PROFILE=<your-profile>
LAKEBASE_ENDPOINT=projects/undercover/branches/dev/endpoints/primary
UNDERCOVER_HANDLER_EMAILS=HND-01=<your workspace email>
UNDERCOVER_HANDLER_EMAIL=<your workspace email>
UNDERCOVER_API_KEY=<run: python -c "import secrets; print(secrets.token_urlsafe(32))">
UNDERCOVER_SIGN_IN_SECRET=<another one, the same way>
UNDERCOVER_CONTEXT=http://127.0.0.1:8000/context/mcp
EOF
set -a; source .env; set +a
```

Then, one terminal each:

```bash
# the backend and the context layer (seeds the undercover schema on dev)
uv run uvicorn --app-dir apps/undercover main:app --port 8000

# the claim agent, in its own schema
LAKEBASE_SCHEMA=undercover_agent uv run uvicorn --app-dir apps/uc-agent runtime.main:app --port 8080

# the Copilot, in its own schema, without the agent's key
LAKEBASE_SCHEMA=undercover_copilot env -u UNDERCOVER_API_KEY \
  uv run uvicorn --app-dir apps/uc-copilot runtime.main:app --port 8081

# the dashboard on http://localhost:5173
npm run dev:dashboard
```

There is no Databricks proxy on the laptop, so Vite's dev proxy plays its part: it
sends `X-Forwarded-Email: $UNDERCOVER_HANDLER_EMAIL` with every `/api` request. Open
the dashboard and work a claim. Its steps, checkpoints and memory land in `dev`.

Checks, from `databricks/`:

```bash
uv run ruff check && uv run pyright && uv run pytest --cov   # Python, ≥80% coverage
npm run check:ts                                             # the dashboard
```

The tests never call a model, Databricks or Lakebase; they use stubs and SQLite.

**From the docs**

- [Agent Server](https://docs.databricks.com/aws/en/agents/deploy/agent-server).
  `DurableAgentServer` runs locally with a local Runtime Store, so the same
  `POST /api/invocations` works on the laptop and when deployed.

---

## Step 6. Keep the secrets in a secret scope

```bash
databricks --profile "$P" secrets create-scope undercover
python -c "import secrets; print(secrets.token_urlsafe(32))" | \
  databricks --profile "$P" secrets put-secret undercover api-key
python -c "import secrets; print(secrets.token_urlsafe(32))" | \
  databricks --profile "$P" secrets put-secret undercover sign-in-secret
```

`api-key` is the agent's key (`UNDERCOVER_API_KEY`). The backend checks it on the
agent's calls, and the agent checks it on the backend's. `sign-in-secret` signs the
Copilot's hand-over tokens; only the backend holds it. Both values go straight from
the generator into the scope, so they're never printed.

**From the docs**

- [Secret management](https://docs.databricks.com/aws/en/security/secrets/). A scope
  holds secrets, and ACLs say who can `READ` them. An app gets a secret in two ways:
  as a **resource** in `app.yaml` (`valueFrom`), which the backend uses, or by reading
  it at runtime with `w.secrets.get_secret`, which the claim agent does. That second
  way is set by `DATABRICKS_SECRET_UNDERCOVER_API_KEY=undercover/api-key` in its
  `app.yaml`; see `src/agent/readiness.py`.

---

## Step 7. Create the `undercover` app and give it its resources

```bash
databricks --profile "$P" apps create undercover
databricks --profile "$P" apps get undercover -o json | \
  jq '{url, sp: .service_principal_client_id}'
```

Note the URL; the agents need it in step 9. Then attach what the app may use. Note
that `create-update` replaces the whole resource list:

```bash
DB=$(databricks --profile "$P" postgres list-databases projects/undercover/branches/production -o json | jq -r '.[0].name')
databricks --profile "$P" apps create-update undercover resources --json "{
  \"app\": {\"resources\": [
    {\"name\": \"postgres\", \"postgres\": {
       \"branch\": \"projects/undercover/branches/production\",
       \"database\": \"$DB\", \"permission\": \"CAN_CONNECT_AND_CREATE\"}},
    {\"name\": \"api-key\", \"secret\": {\"scope\": \"undercover\", \"key\": \"api-key\", \"permission\": \"READ\"}},
    {\"name\": \"sign-in-secret\", \"secret\": {\"scope\": \"undercover\", \"key\": \"sign-in-secret\", \"permission\": \"READ\"}}
  ]}}"
```

The `postgres` resource creates a Postgres role for the app's SP, with
`CONNECT_AND_CREATE` on the database, and sets `PGHOST`, `PGUSER` and the other
`PG*` variables. The secret resources are what `valueFrom: "api-key"` and
`valueFrom: "sign-in-secret"` in `apps/undercover/app.yaml` refer to.

**From the docs**

- [Lakebase in Databricks Apps](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/lakebase).
  Adding a database resource makes a role named after the SP's client id and puts
  the connection settings in the app's environment.
- [App resources](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/resources).
  Resources are how an app is granted things (secrets, databases, other apps)
  without credentials in code. `app.yaml` refers to them by name with `valueFrom`.
- [Apps authorization](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/auth).
  An app acts as its SP (*app authorization*); acting as the signed-in user (*user
  authorization*) is a Public Preview we don't use.

---

## Step 8. Deploy the backend first

```bash
npm run build      # the dashboard, into src/dashboard/dist
export UNDERCOVER_HANDLER_EMAILS="HND-01=<your workspace email>"
export UNDERCOVER_AGENT="https://agent-bricks-uc-agent-<workspace-id>.aws.databricksapps.com"
export UNDERCOVER_COPILOT="https://agent-bricks-uc-copilot-<workspace-id>.aws.databricksapps.com"
uv run scripts/bundle.py undercover      # assembles build/undercover/

ME=$(databricks --profile "$P" current-user me -o json | jq -r .userName)
databricks --profile "$P" sync build/undercover "/Workspace/Users/$ME/undercover"
databricks --profile "$P" apps deploy undercover --source-code-path "/Workspace/Users/$ME/undercover"
```

`bundle.py` copies only what the app runs:
- `backend/`, `context/` and `on_databricks/` (no tests);
- `data/` and the built dashboard;
- `main.py`, which joins the backend and the MCP server in one Starlette app;
- `app.yaml`, with `${...}` filled from your shell;
- a `requirements.txt` exported from the `app` dependency group.

The agents' URLs follow the pattern above; use `databricks apps list` to check your
workspace id. On its first start the app seeds the `undercover` schema as its own
SP, so the SP owns those tables. This is why the backend goes first.
`UNDERCOVER_HANDLER_EMAILS` maps workspace emails to the seeded handlers (`HND-01`
is Dana, a senior handler who can sign off payouts over the limit).

**From the docs**

- [Deploy a Databricks app](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/deploy).
  Code is synced to a workspace folder, then deployed from it. Each deploy is a
  snapshot.
- [Configure app execution with app.yaml](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/app-runtime).
  `command` starts the app (uvicorn on port 8000), `env` sets variables, and
  `valueFrom` reads a resource.
- [Manage dependencies](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/dependencies).
  A Python app's `requirements.txt` is installed before it starts.
- [Databricks Apps templates](https://developers.databricks.com/docs/apps/overview).
  `databricks apps init` and AppKit scaffold TypeScript/Express apps. Our backend is
  FastAPI, so we deploy it as a plain Python app instead.

---

## Step 9. Deploy the two agents with Agent Bricks

```bash
export UNDERCOVER_URL=$(databricks --profile "$P" apps get undercover -o json | jq -r .url)
AB=~/.local/share/uv/tools/databricks-agentbricks/bin/python

uv run scripts/bundle.py uc-agent        # assembles build/uc-agent/
(cd build/uc-agent && DATABRICKS_CONFIG_PROFILE="$P" $AB ../../scripts/deploy_scale_to_zero.py uc-agent --source . --no-wait)
agentbricks deployments wait agent-bricks-uc-agent --profile "$P"   # exit 75: still deploying, run it again

uv run scripts/bundle.py uc-copilot
(cd build/uc-copilot && DATABRICKS_CONFIG_PROFILE="$P" $AB ../../scripts/deploy_scale_to_zero.py uc-copilot --source . --no-wait)
agentbricks deployments wait agent-bricks-uc-copilot --profile "$P"
```

Each agent bundle holds:
- `agent/` and `on_databricks/`;
- `runtime/main.py`, which builds the `DurableAgentServer`;
- `agent.toml`;
- `app.yaml`, which points `UNDERCOVER_API` and `UNDERCOVER_CONTEXT` at the
  `undercover` app;
- a `pyproject.toml` and `uv.lock` built from the `agent` dependency group.

Run `bundle.py` again before each redeploy. It keeps the `agent.toml` that
`agentbricks` wrote, which records the tracing experiment.

Then give each agent's SP its Lakebase role and its grants:

```bash
for APP in agent-bricks-uc-agent agent-bricks-uc-copilot; do
  SP=$(databricks --profile "$P" apps get $APP -o json | jq -r .service_principal_client_id)
  databricks --profile "$P" postgres create-role projects/undercover/branches/production --json \
    "{\"spec\":{\"postgres_role\":\"$SP\",\"identity_type\":\"SERVICE_PRINCIPAL\",\"auth_method\":\"LAKEBASE_OAUTH_V1\"}}"
done
AGENT_SP=$(databricks --profile "$P" apps get agent-bricks-uc-agent -o json | jq -r .service_principal_client_id)
databricks --profile "$P" secrets put-acl undercover "$AGENT_SP" READ   # the claim agent fetches its key
```

**Why the deploy script.** Agent Bricks keeps each deployment's invocations in a
*Runtime Store*. By default `agentbricks deploy` asks for a managed one, and on tiers
that require Lakebase scale to zero that request fails with *"Scale-to-zero must be
enabled for this workspace tier"*. `scripts/deploy_scale_to_zero.py` switches the CLI
to its older backend, which stores invocations in a plain Lakebase project
(`agent-bricks-<name>-runtime-store`) that scales to zero. This relies on a private
setting in `databricks-agentbricks` 0.11.0, which is why step 1 pins that version.
The managed memory and session stores fail the same way, which is why the agents
keep checkpoints and memory in our own Lakebase schemas.

No `@app.recover` handler is registered. Each invocation only checks the work, hands
it to a background thread and answers `{"accepted": true}` at once. A stale
invocation fails instead of starting the work twice. The backend notices work it
hasn't heard of for 5 minutes and treats it as stopped.

**From the docs**

- [Agent runtime](https://developers.databricks.com/docs/agents/runtime).
  `DurableAgentServer` takes `POST /api/invocations` with `{id, session_id, input}`,
  saves each invocation in the Runtime Store, and calls your `@app.invoke` handler
  with the input and an `InvocationContext`. `@app.recover` runs instead when an
  attempt went stale. The app runs as its own SP.
- [Agent Server](https://docs.databricks.com/aws/en/agents/deploy/agent-server).
  How requests, sessions and streaming map onto invocations.
- [Lakebase roles](https://docs.databricks.com/aws/en/oltp/projects/authentication).
  `create-role` with `LAKEBASE_OAUTH_V1` lets an SP log in with its OAuth token.

---

## Step 10. Let the apps call each other, and let handlers in

```bash
UC_SP=$(databricks --profile "$P" apps get undercover -o json | jq -r .service_principal_client_id)
COPILOT_SP=$(databricks --profile "$P" apps get agent-bricks-uc-copilot -o json | jq -r .service_principal_client_id)

# the backend calls both agents
for APP in agent-bricks-uc-agent agent-bricks-uc-copilot; do
  databricks --profile "$P" apps update-permissions $APP --json \
    "{\"access_control_list\":[{\"service_principal_name\":\"$UC_SP\",\"permission_level\":\"CAN_USE\"}]}"
done
# both agents call the backend
databricks --profile "$P" apps update-permissions undercover --json \
  "{\"access_control_list\":[
     {\"service_principal_name\":\"$AGENT_SP\",\"permission_level\":\"CAN_USE\"},
     {\"service_principal_name\":\"$COPILOT_SP\",\"permission_level\":\"CAN_USE\"}]}"
```

Every call between apps carries `Authorization: Bearer <the caller's SP token>`
(`src/on_databricks/app_auth.py`), which the proxy checks against `CAN_USE`. The
proxy keeps `Authorization` for itself, so our own credentials ride in headers of
their own:
- `X-API-Key` carries the agent's key, both ways.
- `X-UnderCover-Sign-In` carries the Copilot's hand-over: a 30-minute token that the
  backend signs with `sign-in-secret`, naming the handler.

Handlers are workspace users. Add a person to the workspace, give them `CAN_USE` on
`undercover`, and add their email to `UNDERCOVER_HANDLER_EMAILS`, then redeploy the
backend.

**From the docs**

- [HTTP headers](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/http-headers).
  The proxy signs the visitor in and sets `X-Forwarded-Email`, which the backend
  trusts to name the handler.
- [Connect to an app](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/connect-local).
  Calling an app from code with an OAuth token, which is how one app calls another.

---

## Step 11. Try it

1. Open the `undercover` URL. You're signed in through the workspace, and the
   dashboard shows you as your mapped handler.
2. Start a dispatch with 3 agents and watch claims get worked.
3. Sign off a payout over the limit, then watch it get paid.
4. Ask the Copilot "What needs me today?", then start a new conversation and check
   that it remembers your earlier one.
5. Call the agent directly, with your OAuth token for the proxy and the agent's key
   for the agent:

```bash
AGENT_URL=$(databricks --profile "$P" apps get agent-bricks-uc-agent -o json | jq -r .url)
TOKEN=$(databricks auth token --profile "$P" | jq -r .access_token)
KEY=$(databricks --profile "$P" secrets get-secret undercover api-key -o json | jq -r .value | base64 -d)
curl -s "$AGENT_URL/api/invocations" -H "Authorization: Bearer $TOKEN" -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d "{\"id\": \"$(uuidgen)\", \"input\": {\"operation\": \"health\"}}"
# {"id": "...", "status": "completed", "output": {"healthy": true}}
```

`agentbricks endpoint invoke agent-bricks-uc-agent --path /api/invocations --json ...`
signs the call for you too, but it can't add `X-API-Key`, so the agent refuses it
with a 401. That refusal is a useful check in itself.

**From the docs**

- [Query a deployed agent](https://docs.databricks.com/aws/en/agents/query-llms).
  Deployed agents accept OAuth tokens only (no personal access tokens), which is
  why the call carries a token from `databricks auth token`.

---

## Step 12. Watch it

```bash
agentbricks deployments logs agent-bricks-uc-agent --profile "$P"
databricks --profile "$P" apps logs undercover
```

Traces of every model call go to the MLflow experiment named in each agent's
`agent.toml` (`[tracing]`). Open it from the workspace's *Experiments* page.

**From the docs**

- [Agent memory and sessions](https://developers.databricks.com/docs/agents/memory).
  Agent Bricks offers managed memory and session stores, used through
  `databricks_agentkit.langgraph.checkpointer()` and memory tools. On tiers that
  refuse them (step 9), LangGraph's own `PostgresSaver` and `PostgresStore` on your
  Lakebase do the same job, which is what we use. Our memory recalls a customer's
  or handler's newest items. The *Lakebase Agent Memory* template shows how to add
  semantic search later.

---

## Step 13. Day 2: restart, redeploy, tear down

- **Apps stop after 24 hours on Free Edition.** Start them again:
  `databricks apps start undercover` and
  `agentbricks deployments start agent-bricks-uc-agent` (and the Copilot).
- **Redeploy** after a change: run `bundle.py` again, then repeat that app's deploy
  command from step 8 or 9.
- **Tear down**, in this order:
  - `databricks apps delete undercover`;
  - `agentbricks deployments delete agent-bricks-uc-agent`, and the same for
    `agent-bricks-uc-copilot`;
  - `databricks postgres delete-project undercover`, and the two
    `agent-bricks-uc-*-runtime-store` projects;
  - `databricks secrets delete-scope undercover`.
