# Deploying UnderCover on Databricks, step by step

This guide deploys UnderCover to a Databricks workspace:
the backend and dashboard as a plain Databricks App, the claim agent and the Copilot
as two Agent Bricks agents, and every table, checkpoint and memory in Lakebase
Postgres. Each step gives the commands, what they do, and **From the docs**: the
Databricks pages the step follows, with what they say that matters here.

Agents and the app are two separate things, run with their own tools:

| Folder | What it is | On the laptop | On Databricks |
|---|---|---|---|
| `app/` | the `undercover` app: the FastAPI backend, the built dashboard at `/`, and the context layer's MCP server at `/context/mcp` | `databricks apps run-local` | `databricks apps deploy` |
| `agents/uc-agent/` | the claim agent, the dispatcher and the improver, behind `DurableAgentServer` | `agentbricks dev` | `agentbricks deploy uc-agent` |
| `agents/uc-copilot/` | the Copilot, behind `DurableAgentServer` | `agentbricks dev` | `agentbricks deploy uc-copilot` |

The AWS deployment is documented with the project, in [docs/TECH_STACK.md, Deployment](../../docs/TECH_STACK.md#deployment).

> Commands below use `P` for your Databricks CLI profile name. Set it once per
> shell: `export P=<your-profile>`. Each step says which folder it runs from.

## What you end up with

Three Databricks Apps: `undercover`, `agent-bricks-uc-agent` and
`agent-bricks-uc-copilot`. One Lakebase project, `undercover`, has a `production`
branch for the apps and a `dev` branch for your laptop. Each app owns a schema of its
own in `production`: `undercover` (the app's tables), `undercover_agent` and
`undercover_copilot` (each agent's checkpoints and memory).

On Databricks:

```mermaid
flowchart LR
    browser["Handler's browser"] -->|"workspace sign-in"| proxy["Databricks Apps proxy<br/>adds X-Forwarded-Email"]

    subgraph workspace["Databricks workspace"]
        proxy --> app

        app["<b>undercover</b> app<br/>dashboard + FastAPI backend<br/>+ context MCP at /context/mcp"]
        agent["<b>agent-bricks-uc-agent</b><br/>claim agent, dispatcher, improver<br/>DurableAgentServer"]
        copilot["<b>agent-bricks-uc-copilot</b><br/>the Copilot<br/>DurableAgentServer"]

        app -->|"POST /api/invocations<br/>SP token + X-API-Key"| agent
        app -->|"POST /api/invocations<br/>SP token + hand-over"| copilot
        agent -->|"API + /context/mcp<br/>SP token + X-API-Key"| app
        copilot -->|"API + context tools<br/>SP token + X-UnderCover-Sign-In"| app

        subgraph lakebase["Lakebase project undercover, branch production"]
            s_app[("schema undercover<br/>the app's 25 tables")]
            s_agent[("schema undercover_agent<br/>checkpoints + memory")]
            s_copilot[("schema undercover_copilot<br/>checkpoints + memory")]
        end
        app --> s_app
        agent --> s_agent
        copilot --> s_copilot

        rs_agent[("Lakebase project<br/>agent-bricks-uc-agent-runtime-store")]
        rs_copilot[("Lakebase project<br/>agent-bricks-uc-copilot-runtime-store")]
        agent -->|"invocations"| rs_agent
        copilot -->|"invocations"| rs_copilot

        gateway["AI Gateway<br/>system.ai.gpt-oss-120b"]
        agent --> gateway
        copilot --> gateway

        scope[("secret scope undercover")]
        app -.->|"api-key, sign-in-secret,<br/>handler-emails"| scope
        agent -.->|"api-key"| scope

        mlflow["MLflow experiments<br/>/Shared/agentbricks_traces/*"]
        agent -.->|"traces"| mlflow
        copilot -.->|"traces"| mlflow
    end
```

The same diagram as an image, to share: [images/architecture.png](images/architecture.png).

Each app connects to Lakebase as its own service principal (SP) and owns only its
schema; no app reads another's. The agents never touch the app's tables: they go
through its API. Each agent's Runtime Store, where Agent Bricks keeps invocations, is
a Lakebase project of its own, created by `agentbricks deploy`.

On the laptop (step 5), the same three projects run as three processes, against the
`dev` branch:

```mermaid
flowchart LR
    you["Your browser"] --> proxy["run-local proxy :8001<br/>adds X-Forwarded-Email"]
    proxy --> app["app/ :8000<br/>databricks apps run-local"]
    app -->|"/api/invocations"| agent["agents/uc-agent :8080<br/>agentbricks dev"]
    app -->|"/api/invocations"| copilot["agents/uc-copilot :8081<br/>agentbricks dev"]
    agent -->|"API + /context/mcp<br/>X-API-Key"| app
    copilot -->|"API<br/>X-UnderCover-Sign-In"| app

    subgraph dev["Lakebase project undercover, branch dev"]
        d_app[("undercover")]
        d_agent[("undercover_agent")]
        d_copilot[("undercover_copilot")]
    end
    app --> d_app
    agent --> d_agent
    copilot --> d_copilot

    agent --> gateway["AI Gateway<br/>system.ai.gpt-oss-120b"]
    copilot --> gateway
    agent -.->|"traces"| mlflow["local MLflow<br/>(agentbricks dev)"]
```

Every process signs in with your CLI profile, so locally you are the identity
everywhere. Runtime Store state is in memory under `agentbricks dev`.

**How each app finds the others.** The three apps call each other: the app starts the
agents, and the agents call back into the app's API. So each needs the others'
addresses, but no address is written in any `app.yaml`. You don't know an app's URL
until it's created, and the same code has to work on your laptop too.

On Databricks, every app's URL follows one pattern: `https://<app name>-<workspace
id>.<cloud>.databricksapps.com`. Databricks tells each running app its own name and
URL (`DATABRICKS_APP_NAME` and `DATABRICKS_APP_URL`), so an app can work out any
other app's URL by swapping the name in its own. For example, inside `undercover`:

```text
its own URL:          https://undercover-<workspace-id>.aws.databricksapps.com
the claim agent's:    https://agent-bricks-uc-agent-<workspace-id>.aws.databricksapps.com
```

`address()` in `on_databricks/app_auth.py` looks for another app's address in this
order, and takes the first it finds:

1. **A setting** (below), when set: on the laptop, or to point at another address.
2. **The swapped URL**, when the code runs as a deployed app.
3. **A local default**: the port that app uses on the laptop (step 5).

| Who calls | Whom | Setting | Local default |
|---|---|---|---|
| `undercover` | the claim agent | `UNDERCOVER_AGENT` | `http://127.0.0.1:8080` |
| `undercover` | the Copilot | `UNDERCOVER_COPILOT` | `http://127.0.0.1:8081` |
| both agents | the app's API | `UNDERCOVER_API` | `http://127.0.0.1:8000` |
| both agents | the context layer | `UNDERCOVER_CONTEXT` | the app's address + `/context/mcp` |

Knowing the address is only half of a call: the other app's proxy also wants a token
from the caller's service principal, and that principal needs `CAN_USE` on the app it
calls (step 10).

**How settings differ between the laptop and Databricks.** Each folder's `app.yaml`
holds the deployed settings (the `production` branch, the model, which secrets to
fetch). Each folder's `.env` (copied from `.env.example`, git-ignored, never uploaded)
holds the laptop's: the `dev` branch and local keys. `on_databricks/local.py` loads
`.env` over `app.yaml` only when the app runs under the CLI's local runner, which sets
`DATABRICKS_AUTH_TYPE=databricks-cli`. Secrets that `.env` doesn't set are fetched
from the secret scope (`on_databricks/secrets.py`), from the
`DATABRICKS_SECRET_<SETTING>=scope/key` entries in `app.yaml`.

**Code shared between folders.** Each Agent Bricks project uploads only its own
folder, so `on_databricks/` is copied into all three folders, and `agent/` into both
agent folders (the Copilot's `agent/copilot/` is its own).
`agents/uc-copilot/tests/test_shared_code.py` fails if the copies drift apart: change
one, copy it to the others.

---

## Step 0. The ideas behind it

Read these once; every later step refers back to them.

**From the docs**

- [Databricks developer docs: start here](https://developers.databricks.com/docs).
  Databricks groups what we use into three building blocks: **Apps** (your web app,
  hosted and signed in for you), **Lakebase** (managed Postgres) and **Agent Bricks**
  (hosting for agents). Templates exist for each; we don't use them, because our
  backend is Python and the templates are TypeScript (see step 9).
- [What is Agent Bricks?](https://developers.databricks.com/docs/agents/overview) and
  [Develop agents on Databricks](https://docs.databricks.com/aws/en/agents/). An agent
  on Databricks is your own code (LangGraph here) in a Databricks App, run by a
  *durable* server. Every request is an *invocation* with an id, saved before the
  agent runs, so a crash can be noticed and handled. Models are called through the
  workspace's **AI Gateway**, as the app's own identity, so no API keys are needed.
  Traces go to **MLflow**.
- [Agent Bricks CLI](https://developers.databricks.com/docs/agents/cli). One project
  folder holds **one** agent: `agent.toml` names it, and `agentbricks dev`/`deploy`
  run it. There is no multi-agent project, so each agent here has a folder of its
  own under `agents/`.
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

**How it differs from the AWS deployment, and why**

| On AWS | On Databricks | Why |
|---|---|---|
| Supabase sign-in | the Apps proxy's `X-Forwarded-Email` | every app visitor is already signed in to the workspace |
| Supabase Postgres | Lakebase, one schema per app | managed Postgres in the workspace, reached with OAuth tokens |
| AgentCore Runtime | Agent Bricks (`DurableAgentServer`) | Databricks' hosting for agents |
| AgentCore Memory | LangGraph's `PostgresStore` in Lakebase | the managed memory store is refused on this tier (step 8) |
| AgentCore Gateway | the direct route: API with its key, MCP at `/context/mcp` | the agents call the app straight through the proxy |
| Groq / OpenRouter | `system.ai.gpt-oss-120b` through the AI Gateway | no keys, and allowed on Free Edition |
| Langfuse | MLflow tracing | built in to Agent Bricks |
| OpenRouter's Jev judge, a probability for each grade | `system.ai.llama-4-maverick` through the AI Gateway, one grade per claim | Free Edition can't reach OpenRouter; a chat model answers one grade in a JSON schema |
| The handler's Supabase token passed to the Copilot | a 30-minute hand-over token the app signs | the proxy names the Copilot's app as the caller, so the app needs its own proof of which handler the Copilot works for |

---

## Step 1. Install the tools and sign in

```bash
uv tool install databricks-agentbricks==0.11.0   # the Agent Bricks CLI, pinned (step 8 says why)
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
agentbricks --profile "$P" experimental models list
```

This lists the chat models your workspace serves. The agents all use
`system.ai.gpt-oss-120b`: the claim agent, the check for hidden instructions, the
improver and the Copilot. `MODEL_NAME` in each of the three `app.yaml` files selects
it. The evaluations' judge uses another model (below).

In code (`agents/*/agent/harness.py`), every model is
`ChatDatabricks(endpoint=MODEL_NAME, use_ai_gateway=True, workspace_client=...)`. It
calls the model as whoever runs the code (you on the laptop, the app's SP once
deployed), so there's no key to store. Each configuration version still names a
model, but on Databricks every version runs on `MODEL_NAME`.

**The evaluations' judge** grades each explanation the agent gives against the
handler's reason, from F to A, and the improver keeps a new version only if it has a
grade. It runs on `JUDGE_MODEL` (`system.ai.llama-4-maverick` in `app/app.yaml`), a
different family from the agent's model, so it doesn't favour wording like its own.
`app/backend/judge.py` posts to the same AI Gateway path the agents' `ChatDatabricks`
uses (`/ai-gateway/mlflow/v1/chat/completions`), as the app's own identity, with a JSON
schema for the answer: a letter and yes or no for two checks (same grounds, same
section of the policy). A claim's score is the letter's level, 0 (F) to 3 (A). The
Gateway rate-limits a burst of calls (*429 Too Many Requests*), so each claim is
graded in the background as soon as the agent decides it, which spreads the calls
over the run; when the run finishes, only the claims still without a grade are
graded. At most 4 calls go at once, and a refused one is tried again after 1, 2 and 4
seconds. The
workspace serves the model, so grading costs nothing. Leave `JUDGE_MODEL` empty to
skip grading.

`agentbricks experimental models upgrade` (searching other models and prompt
rewrites against an eval set) is not used: it needs each model call to resolve a
model *role* bound in `agent.toml`, and ours call `MODEL_NAME` directly. UnderCover's
own improver does that job in the dashboard.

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

# The database the apps use (app/databricks.yml names it)
databricks --profile "$P" postgres list-databases projects/undercover/branches/production
```

As the project's owner you are already a `databricks_superuser` on every branch,
so you can create schemas on `dev`. Someone else working on `dev` needs a role:
`databricks postgres create-role projects/undercover/branches/dev --json
'{"spec":{"postgres_role":"<their email>","identity_type":"USER","membership_roles":["DATABRICKS_SUPERUSER"]}}'`.

**Never run the app on your laptop against `production`.** Tables are owned by
whoever creates them. If your user creates the `undercover` tables, the deployed
app's SP gets `permission denied`. Let the app create its own tables (step 9).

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
  every compute, which matters in step 8.

---

## Step 4. How the code connects to Lakebase

There's nothing to run in this step. It explains `on_databricks/lakebase.py`, which
every app uses (each project folder has the same copy).

- `LAKEBASE_ENDPOINT` names the compute,
  `projects/undercover/branches/<branch>/endpoints/primary`. Without it, the backend
  uses a SQLite file and the agents keep checkpoints in memory, which is how the
  tests run.
- The host comes from `w.postgres.get_endpoint(...)`, and the database is
  `databricks_postgres`.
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
- **Scale to zero ends connections.** After 5 idle minutes the compute suspends and
  ends every open connection (*"AdminShutdown: terminating connection due to
  administrator command"*), then wakes on the next connection. A pool that keeps a
  dead connection and hands it out fails the next request. So both pools test a
  connection before handing it out and replace a dead one: the app's SQLAlchemy
  engine with `pool_pre_ping=True`, the agents' psycopg pool with
  `check=alive` (`agent/checkpoints.py`). The agents' pool also closes connections
  idle for 4 minutes, before the suspend.
- **The `PG*` variables are ignored.** A `postgres` resource sets `PGHOST`,
  `PGDATABASE` and others, but in an Agent Bricks app they name its Runtime Store, a
  different Lakebase project. The code reads only `LAKEBASE_ENDPOINT`.

**From the docs**

- [Lakebase plugin (AppKit)](https://developers.databricks.com/docs/appkit/v0/plugins/lakebase).
  This is the TypeScript version of the same rules, which we copied into Python:
  - cache the 1-hour token and renew it early;
  - check `PGHOST` against the endpoint (we don't: an agent app's `PGHOST` is its
    Runtime Store's);
  - keep pools inside the compute's connection budget;
  - an app's SP gets `CONNECT_AND_CREATE` and owns only what it creates.
- [Lakebase authentication](https://docs.databricks.com/aws/en/oltp/projects/authentication).
  OAuth tokens as Postgres passwords, generated per identity, with SSL required.

---

## Step 5. Run it on your laptop, on the `dev` branch

Make the three `.env` files from their examples. The app and the claim agent share
one local key, and the app also holds the local hand-over secret:

```bash
cd databricks
KEY=$(openssl rand -hex 32)
SIGN=$(openssl rand -hex 32)
ME=$(databricks --profile "$P" current-user me -o json | jq -r .userName)
sed -e "s|you@example.com|$ME|" -e "s|^UNDERCOVER_API_KEY=$|UNDERCOVER_API_KEY=$KEY|" \
    -e "s|^UNDERCOVER_SIGN_IN_SECRET=$|UNDERCOVER_SIGN_IN_SECRET=$SIGN|" app/.env.example > app/.env
sed -e "s|^UNDERCOVER_API_KEY=$|UNDERCOVER_API_KEY=$KEY|" agents/uc-agent/.env.example > agents/uc-agent/.env
cp agents/uc-copilot/.env.example agents/uc-copilot/.env
```

Then one terminal each:

```bash
# 1. The app on http://localhost:8001 (it seeds the undercover schema on dev)
cd databricks/app
(cd dashboard && npm install && npm run build)
uv sync
databricks apps run-local --profile "$P"

# 2. The claim agent on http://localhost:8080
cd databricks/agents/uc-agent
uv sync
agentbricks --profile "$P" dev --app-port 8080

# 3. The Copilot on http://localhost:8081
cd databricks/agents/uc-copilot
uv sync
agentbricks --profile "$P" dev --app-port 8081
```

`run-local`'s proxy on 8001 answers before the app has started, with *Error
forwarding request* until the app logs *Application startup complete* (it seeds on
its first start, which takes a little longer). Then open http://localhost:8001 and
work a claim; its steps, checkpoints and memory land in
`dev`. `run-local` starts the app on port 8000 behind a local proxy on 8001 that signs
you in as the workspace's would, adding `X-Forwarded-Email: <you>`. The backend
refuses any request carrying a second `X-Forwarded-Email`, so a caller can't name
someone else beside the proxy's header. `agentbricks dev` wraps the same local runner,
with a local Runtime Store and a local MLflow server for traces (its banner prints the
address). For the dashboard with hot reload, also run `npm run dev` in
`app/dashboard/`; it sends `/api` to the proxy on 8001.

`uv sync` makes each folder's `.venv`. Leave out `run-local --prepare-environment`:
it tries to create `.venv` again and stops because one exists.

Checks, in each of `app/`, `agents/uc-agent/` and `agents/uc-copilot/`:

```bash
uv run ruff check && uv run pyright && uv run pytest --cov   # ≥80% coverage
```

and in `app/dashboard/`: `npm run check` (Prettier, ESLint, tsc, Vitest). The tests
never call a model, Databricks or Lakebase; they use stubs and SQLite.

**From the docs**

- [Develop Databricks apps](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/app-development).
  Local development before deploying. `databricks apps run-local --help` covers the
  runner itself: it runs `app.yaml`'s `command` with `app.yaml`'s `env`, behind a
  local proxy (`--port`, 8001) in front of the app (`--app-port`, 8000). That proxy
  adds `X-Forwarded-Email` as the deployed one does (checked on this build).
- [Agent Bricks CLI](https://developers.databricks.com/docs/agents/cli), `dev`.
  Runs the agent with a local Runtime Store, so the same `POST /api/invocations`
  works on the laptop and when deployed.
- [Agent Server](https://docs.databricks.com/aws/en/agents/deploy/agent-server).

---

## Step 6. Keep the secrets in a secret scope

```bash
databricks --profile "$P" secrets create-scope undercover
openssl rand -hex 32 | tr -d '\n' | \
  databricks --profile "$P" secrets put-secret undercover api-key
openssl rand -hex 32 | tr -d '\n' | \
  databricks --profile "$P" secrets put-secret undercover sign-in-secret
printf "HND-01=%s" "$(databricks --profile "$P" current-user me -o json | jq -r .userName)" | \
  databricks --profile "$P" secrets put-secret undercover handler-emails
```

- `api-key` is the agent's key (`UNDERCOVER_API_KEY`). The app checks it on the
  agent's calls, and the agent checks it on the app's.
- `sign-in-secret` signs the Copilot's hand-over tokens; only the app holds it.
- `handler-emails` (`UNDERCOVER_HANDLER_EMAILS`) maps workspace emails to the seeded
  handlers. `HND-01` is Dana, a senior handler who can sign off payouts over the
  limit. Add more as `HND-01=a@x.com,HND-02=b@x.com`. It is a secret only to keep
  emails out of git.

The keys go straight from the generator into the scope, so they're never printed.
`put-secret` stores exactly what it reads, so the commands drop the trailing newline:
a key ending in one could never be sent in a header.

**From the docs**

- [Secret management](https://docs.databricks.com/aws/en/security/secrets/). A scope
  holds secrets, and ACLs say who can `READ` them. Our apps read them at startup
  with `w.secrets.get_secret`, as `app.yaml`'s `DATABRICKS_SECRET_<SETTING>=scope/key`
  entries say. The `undercover` app gets `READ` through secret resources in
  `app/databricks.yml` (step 9); the claim agent gets it through an ACL (step 8).

---

## Step 7. Know what each deploy uploads

There's nothing to run in this step.

- **`agentbricks deploy`** uploads the agent's folder with `databricks sync`, which
  skips what `.gitignore` lists: `.env`, `.venv/`, `.agentbricks/`. On Databricks the
  app runs `uv run start-server` (`app.yaml`), which installs the folder's
  `pyproject.toml` and starts `runtime/main.py`.
- **`databricks apps deploy`** in `app/` deploys the folder as the Asset Bundle that
  `app/databricks.yml` describes. Its `sync` section adds the dashboard's build
  (`dashboard/dist/`, git-ignored) and leaves out the dashboard's sources, the tests
  and `.env`. On Databricks the app runs `uv run python main.py`.

To see the app's upload without deploying:
`databricks --profile "$P" bundle sync --dry-run --full` in `app/`.

**From the docs**

- [Configure app execution with app.yaml](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/app-runtime).
  `command` starts the app and `env` sets variables. We use plain `value`s only:
  `valueFrom` would need every resource supplied by hand under `run-local`, so
  secrets are fetched at runtime instead.
- [Manage dependencies](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/dependencies).
  A `pyproject.toml` with `uv.lock` is installed with uv before the app starts.

---

## Step 8. Deploy the two agents with Agent Bricks

The agents go first, because the app's bundle grants the app `CAN_USE` on them, and
they must exist for that. They never touch the app's tables, so the app's identity
still creates and owns `undercover` in step 9.

```bash
cd databricks/agents/uc-agent
agentbricks --profile "$P" deploy uc-agent --source . --no-wait
agentbricks --profile "$P" deployments wait agent-bricks-uc-agent   # exit 75: still deploying, run it again

cd ../uc-copilot
agentbricks --profile "$P" deploy uc-copilot --source . --no-wait
agentbricks --profile "$P" deployments wait agent-bricks-uc-copilot
```

**On a workspace that requires scale to zero** (Free Edition, for one), `agentbricks
deploy` fails with *"Scale-to-zero must be enabled for this workspace tier"*. Use the
script in each agent folder instead of `agentbricks deploy`, with the same arguments:

```bash
AB=~/.local/share/uv/tools/databricks-agentbricks/bin/python
DATABRICKS_CONFIG_PROFILE="$P" $AB scripts/deploy_scale_to_zero.py uc-agent --source .
```

Leave out `--no-wait` with the script: it hands the deploy to a fresh `agentbricks`
process that doesn't carry the script's switch, and that process fails with the same
scale-to-zero error. If it already did, run the script again without it; the app is
reused.

Each agent's Runtime Store is a Lakebase project of its own. With `undercover`, that
makes 3, the limit on Free Edition (*"workspace projects limit exceeded"*). Delete
any Runtime Store an earlier, deleted agent left behind first
(`databricks postgres list-projects`).

Agent Bricks keeps each deployment's invocations in a *Runtime Store*. By default it
asks for a managed one, which such tiers refuse. The script switches the CLI to its
older backend, which keeps invocations in a plain Lakebase project
(`agent-bricks-<name>-runtime-store`) that scales to zero. It relies on a private
setting in `databricks-agentbricks` 0.11.0, which is why step 1 pins that version.
The managed memory and session stores fail the same way, which is why the agents keep
checkpoints and memory in our own Lakebase schemas.

Then give each agent's service principal (SP) a Lakebase role that may create its
schema, and the claim agent `READ` on the scope for its key:

```bash
for APP in agent-bricks-uc-agent agent-bricks-uc-copilot; do
  SP=$(databricks --profile "$P" apps get $APP -o json | jq -r .service_principal_client_id)
  databricks --profile "$P" postgres create-role projects/undercover/branches/production --json \
    "{\"spec\":{\"postgres_role\":\"$SP\",\"identity_type\":\"SERVICE_PRINCIPAL\",\"auth_method\":\"LAKEBASE_OAUTH_V1\"}}"
done
AGENT_SP=$(databricks --profile "$P" apps get agent-bricks-uc-agent -o json | jq -r .service_principal_client_id)
databricks --profile "$P" secrets put-acl undercover "$AGENT_SP" READ
```

`create-role` gives a login and nothing more, so the agent's first request fails with
*"permission denied for database databricks_postgres"* until it may create a schema.
As the project's owner, run this on `production` for each agent's SP client id, in the
Lakebase SQL editor or any Postgres client:

```sql
GRANT CREATE ON DATABASE databricks_postgres TO "<agent SP client id>";
```

The grant creates no tables, so each agent still owns the schema it creates.

**Turn on tracing**, once per agent, before its first deploy (or redeploy after):

```bash
cd databricks/agents/uc-agent
agentbricks --profile "$P" tracing bind --experiment-name /Shared/agentbricks_traces/uc-agent
cd ../uc-copilot
agentbricks --profile "$P" tracing bind --experiment-name /Shared/agentbricks_traces/uc-copilot
```

This writes `[tracing] experiment_name` into `agent.toml`, and the next deploy
creates that experiment and attaches it to the agent's app as a resource
(`agentbricks-trace-experiment`, beside `postgres-runtime-store`). `configure_tracing()` in
`agent/agentbricks.py` reads the experiment from the app's environment and turns
tracing off when there is none, so without the binding the agent runs fine but
records no traces. Commit the
changed `agent.toml`: it is part of the agent's configuration.

**How the claim agent checks its key.** Its `X-API-Key` check runs before any
invocation, and on Databricks the key is only in the secret scope until something
fetches it. So the check fetches the secrets once (`readiness.key()`) before
comparing, and it refuses every invocation if there's still no key: an empty key
would otherwise match a request that sends none.

No `@app.recover` handler is registered. Each invocation only checks the work, hands
it to a background thread and answers `{"accepted": true}` at once. A stale
invocation fails instead of starting the work twice. The app notices work it hasn't
heard of for 5 minutes and treats it as stopped.

**From the docs**

- [Agent runtime](https://developers.databricks.com/docs/agents/runtime).
  `DurableAgentServer` takes `POST /api/invocations` with `{id, session_id, input}`,
  saves each invocation in the Runtime Store, and calls your `@app.invoke` handler
  with the input and an `InvocationContext`. `@app.recover` runs instead when an
  attempt went stale. The app runs as its own SP.
- [Agent Bricks CLI](https://developers.databricks.com/docs/agents/cli), `deploy` and
  `deployments wait`. A deploy uploads the folder, creates the app
  `agent-bricks-<name>`, binds an MLflow experiment and starts it.
- [Lakebase roles](https://docs.databricks.com/aws/en/oltp/projects/authentication).
  `create-role` with `LAKEBASE_OAUTH_V1` lets an SP log in with its OAuth token.

---

## Step 9. Deploy the app

```bash
cd databricks/app
(cd dashboard && npm run build)
databricks --profile "$P" bundle validate
databricks --profile "$P" apps deploy
```

Run from a folder with a `databricks.yml`, `databricks apps deploy` validates the
bundle, uploads it, creates the `undercover` app with the resources the bundle lists,
and starts it. The resources:

- **`postgres`** on `undercover/production`, `CAN_CONNECT_AND_CREATE`. This makes a
  Postgres role for the app's SP and sets `PGHOST`, `PGUSER` and the other `PG*`
  variables. On its first start the app seeds the `undercover` schema as its own SP,
  so the SP owns those tables.
- **three `secret`s**, `READ`: `api-key`, `sign-in-secret`, `handler-emails`.
- **two `app`s**, `CAN_USE`: `agent-bricks-uc-agent` and `agent-bricks-uc-copilot`,
  so the app can call them.

Redeploy the same way after a change, rebuilding the dashboard first if it changed.

The app's logs may show `[BUILD] [ERROR] Security scan failed: scanner run failed`.
That is Databricks' own dependency scanner failing to run, not our code; the deploy
goes on and the app starts. Check `databricks apps get undercover` shows it
`RUNNING`.

**From the docs**

- [Databricks Asset Bundles for apps](https://docs.databricks.com/aws/en/dev-tools/bundles/apps-tutorial).
  `databricks.yml` describes the app and its resources as code, so a redeploy keeps
  them; `databricks apps deploy` runs `bundle deploy` and then starts the app.
- [App resources](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/resources).
  Resources are how an app is granted things (secrets, databases, other apps)
  without credentials in code.
- [Lakebase in Databricks Apps](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/lakebase).
  A database resource makes a role named after the SP's client id and puts the
  connection settings in the app's environment.
- [Apps authorization](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/auth).
  An app acts as its SP (*app authorization*); acting as the signed-in user (*user
  authorization*) is a Public Preview we don't use.
- [Databricks Apps templates](https://developers.databricks.com/docs/apps/overview).
  `databricks apps init` and AppKit scaffold TypeScript/Express apps. Our backend is
  FastAPI, so we deploy it as a Python app instead.

---

## Step 10. Let the agents call the app, and let handlers in

```bash
COPILOT_SP=$(databricks --profile "$P" apps get agent-bricks-uc-copilot -o json | jq -r .service_principal_client_id)
databricks --profile "$P" apps update-permissions undercover --json \
  "{\"access_control_list\":[
     {\"service_principal_name\":\"$AGENT_SP\",\"permission_level\":\"CAN_USE\"},
     {\"service_principal_name\":\"$COPILOT_SP\",\"permission_level\":\"CAN_USE\"}]}"
```

The app's `CAN_USE` on the agents came with its bundle (step 9); this is the other
direction. Every call between apps carries `Authorization: Bearer <the caller's SP
token>` (`on_databricks/app_auth.py`), which the proxy checks against `CAN_USE`. The
proxy keeps `Authorization` for itself, so our own credentials ride in headers of
their own:
- `X-API-Key` carries the agent's key, both ways.
- `X-UnderCover-Sign-In` carries the Copilot's hand-over: a 30-minute token that the
  app signs with `sign-in-secret`, naming the handler.

Handlers are workspace users. Add a person to the workspace, give them `CAN_USE` on
`undercover`, add their email to the `handler-emails` secret, and restart the app
(`databricks apps stop undercover && databricks apps start undercover`).

**From the docs**

- [HTTP headers](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/http-headers).
  The proxy signs the visitor in and sets `X-Forwarded-Email`, which the app trusts
  to name the handler.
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
5. On the Scoreboard, run an evaluation (tiny is enough). Each claim it decides gets a
   *Judge's grade* from F to A, and the evaluation page shows their average.

   The queue during a dispatch, with the Copilot open:

   ![The claims queue with a dispatch running and the Copilot open](images/queue.png)

   A decided claim, and the Copilot's answer to "What needs me today?":

   ![Claim CLM-1003, approved, next to the Copilot's list of what needs attention](images/claim.png)

6. Call the agent directly, with your OAuth token for the proxy and the agent's key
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
agentbricks --profile "$P" deployments logs agent-bricks-uc-agent
databricks --profile "$P" apps logs undercover
```

### Tracing: what it records and how to read it

A **trace** is the record of one piece of the agent's work as a tree of *spans*: one
claim worked, from the first message to the decision. Each model call is a span with
its prompt, answer, token counts and latency, and so is each tool call (`get_claim`,
`read_section`, `calculate_payout`, memory) with its inputs and outputs. It is how you
see *why* the agent decided what it did, and where the time and tokens went.

**How it is wired**, from setting to span:

1. `agentbricks tracing bind` (step 8) writes `[tracing] experiment_name` into
   `agent.toml`.
2. `agentbricks deploy` creates that MLflow experiment, attaches it to the app as a
   resource (`agentbricks-trace-experiment`, `CAN_EDIT` for the app's SP), and
   writes `MLFLOW_TRACKING_URI=databricks` and `MLFLOW_EXPERIMENT_ID=<id>` into the
   folder's `app.yaml`. (The deploy rewrites `app.yaml` each time, dropping comments
   and adding its Runtime Store settings. The committed `app.yaml` files keep
   `<experiment-id>` instead of the real id, which identifies your workspace in a
   public repository: after a deploy, run `git checkout -- app.yaml` in the agent's
   folder rather than commit the id. The deployed app keeps the real one.)
3. At startup, `configure_tracing()` (`agent/agentbricks.py`) finds those settings
   and turns on MLflow's LangChain autologging. Without them it turns tracing off.
4. Every LangGraph run is then recorded. `agent/tracing.py` names each claim's run
   `<claim id>/<thread id>` and tags it with its dispatch run (and its improvement
   round), so the traces of one claim, one dispatch or one round can be found
   together. The improver's work is named `Improver <round id>`.

**Where to read them**

- **In the workspace:** *Experiments* in the left sidebar, then
  `/Shared/agentbricks_traces/uc-agent` (or `uc-copilot`), then the **Traces** tab.
  Click a trace for its tree of spans. The agent's page (*Agents*, then the agent)
  links to the same experiment.
- **In the terminal**, in the agent's folder:
  `agentbricks --profile "$P" tracing list` for recent traces, and
  `agentbricks --profile "$P" tracing get <trace id>` for one trace's status,
  latency, span count and previews.
- **On the laptop:** `agentbricks dev` starts a local MLflow server and sends the
  traces there; its banner prints the address (`Traces http://127.0.0.1:...`). Open
  it and choose the experiment named after the agent.

**On Free Edition the deployed agents' experiments stay empty.** MLflow records each
trace in the app, then uploads its body (`traces.json`) to the workspace's storage
host, `<region>.storage.cloud.databricks.com`. A Free Edition app may reach only
trusted domains, and that upload is refused. The agent's logs show it:

```
WARNING mlflow.tracing.export.mlflow_v3: Failed to send trace to MLflow backend:
HTTPSConnectionPool(host='us-east-2.storage.cloud.databricks.com', port=443): ...
[Errno 111] Connection refused
```

The agents work as normal; only the traces are lost. This is the workspace, not our
code: an Agent Bricks template agent deployed on the same workspace got an empty
experiment too. Read traces locally with `agentbricks dev` instead, which records them in
full (a claim's trace holds every `ChatDatabricks` call and tool call). On a paid
workspace the same deploy records them in the experiment.

**The agent's page in the workspace** (*Agents*, then the agent) has a *Setup
checklist*. It shows what the active deployment's `agent.toml` declares, not what
the code does, so on this build expect:

| Row | Shows | Why |
|---|---|---|
| Tools | 0 tools | our tools are LangGraph tools in the code (`agent/tools.py`, `agent/copilot/tools.py`); the row counts only tools declared with `agentbricks tools add` (MCP servers, UC functions) |
| Memory store | None declared | the managed memory store is refused on this tier (step 8); memory is LangGraph's `PostgresStore` in our schema |
| Session store | None declared | likewise refused; checkpoints are LangGraph's `PostgresSaver` in our schema |
| Tracing | configured, once bound | *None declared* means `agent.toml` has no `[tracing]`: run `tracing bind` (step 8) and redeploy |
| Deploy | Deployed | |

So *2 of 5 configured* (tracing and deploy) is right for this build. On a workspace
that allows the managed stores, binding them would mark those rows too.

**From the docs**

- [Agent memory and sessions](https://developers.databricks.com/docs/agents/memory).
  Agent Bricks offers managed memory and session stores, used through
  `databricks_agentkit.langgraph.checkpointer()` and memory tools. On tiers that
  refuse them (step 8), LangGraph's own `PostgresSaver` and `PostgresStore` on your
  Lakebase do the same job, which is what we use. Our memory recalls a customer's
  or handler's newest items. The *Lakebase Agent Memory* template shows how to add
  semantic search later.

---

## Step 13. Day 2: restart, redeploy, tear down

- **Apps stop after 24 hours on Free Edition.** Start them again:
  `databricks apps start undercover` and
  `agentbricks deployments start agent-bricks-uc-agent` (and the Copilot). For a
  minute or so after a start, `databricks apps get` may say *"App has not been
  deployed yet"* while the last deployment comes back; if it stays that way,
  redeploy (step 8 or 9). The app answers *"The agent isn't answering"* while an
  agent is stopped.
- **Redeploy** after a change: in that folder, repeat its deploy command from step 8
  or 9. A change to shared code goes to every copy first (the drift test says which).
  Redeploying the claim agent restarts it, which ends any dispatch, evaluation or
  improvement round it was working. The app marks such work stopped only when new
  work starts, so start a new dispatch afterwards; it picks up the stranded claims.
- **Look inside Lakebase.** You are the project's owner, so you can read every schema
  on both branches. Read; don't create or change tables on `production`, which the
  apps' SPs own (step 3). Three ways in:
  - *In the workspace:* open **Lakebase** from the sidebar, then the UnderCover
    project, pick a branch, and use its **SQL editor** or table browser. Nothing to
    install.
  - *From Python*, in `app/` (uses the same OAuth token code as the apps):

    ```bash
    cd databricks/app
    DATABRICKS_CONFIG_PROFILE="$P" uv run python -c '
    import psycopg
    from on_databricks import lakebase
    ep = "projects/undercover/branches/production/endpoints/primary"
    with psycopg.connect(lakebase.conninfo(ep), password=lakebase.password(ep)) as db:
        print(db.execute("select status, count(*) from undercover.claims group by 1").fetchall())'
    ```

  - *With `psql` 14 or later* (older ones fail with *"Connection does not have SNI"*,
    as Ubuntu 20.04's `psql` 12 does). The password is a 1-hour OAuth token:

    ```bash
    EP=projects/undercover/branches/production/endpoints/primary
    export PGPASSWORD=$(databricks --profile "$P" postgres generate-database-credential $EP -o json | jq -r .token)
    HOST=$(databricks --profile "$P" postgres get-endpoint $EP -o json | jq -r .status.hosts.host)
    psql "host=$HOST dbname=databricks_postgres user=<your workspace email> sslmode=require"
    ```

  Swap `production` for `dev` to see the laptop's data. The schemas: `undercover`
  (the app's 25 tables: claims, steps, runs, payments...), `undercover_agent` and
  `undercover_copilot` (LangGraph's `checkpoints*` tables and `store`, where memory
  lives). A suspended compute wakes on the first connection, which takes a few
  seconds.
- **Tear down**, in this order:
  - `databricks bundle destroy` in `app/` (deletes the `undercover` app);
  - `agentbricks deployments delete agent-bricks-uc-agent`, and the same for
    `agent-bricks-uc-copilot`;
  - `databricks postgres delete-project undercover`, and the two
    `agent-bricks-uc-*-runtime-store` projects;
  - `databricks secrets delete-scope undercover`.

---

## Troubleshooting: every error met while deploying this build

| What you see | Why | Fix |
|---|---|---|
| `Scale-to-zero must be enabled for this workspace tier` from `agentbricks deploy` | the tier refuses the managed Runtime Store | deploy with `scripts/deploy_scale_to_zero.py` (step 8) |
| `Deployment ... has no deployed source` after `deploy_scale_to_zero.py ... --no-wait` | `--no-wait` hands the deploy to a fresh `agentbricks` process without the script's switch, which hits the error above | run the script again without `--no-wait`; the app is reused |
| `workspace projects limit exceeded ... limit:"3"` | each agent's Runtime Store is a Lakebase project, beside `undercover` | delete Runtime Stores of agents that no longer exist (`databricks postgres list-projects`) |
| `{"detail":"The agent's key is missing or wrong"}` | the caller sent no `X-API-Key`, or the wrong one; `agentbricks endpoint invoke` can't send it | call with curl and the key (step 11); check the claim agent has `READ` on the scope (step 8) |
| `permission denied for database databricks_postgres` from an agent | its role can log in but not create its schema | `GRANT CREATE ON DATABASE databricks_postgres TO "<SP client id>"` (step 8) |
| `PGHOST ... isn't LAKEBASE_ENDPOINT ...` | an older copy of `lakebase.py` compared them; an agent's `PGHOST` is its Runtime Store's | update `on_databricks/lakebase.py` from `app/` in every folder |
| A claim *Refer*red with `AdminShutdown: terminating connection due to administrator command` | the compute scaled to zero and ended a pooled connection the agent then used | fixed by the pool's connection check (step 4); redeploy the agents if they predate it, then decide the claim as a handler |
| `[BUILD] [ERROR] Security scan failed` in the app's logs | Databricks' scanner didn't run | nothing; the app still starts (step 9) |
| `databricks apps run-local --prepare-environment`: `A virtual environment already exists` | `uv sync` already made `.venv` | leave out `--prepare-environment` (step 5) |
| `run-local`: `exec: "python": executable file not found` | the shell has no `python` on its path | `app.yaml` runs `uv run python main.py`, which uses the folder's `.venv` |
| `run-local` asks for a value for a `valueFrom` resource | `valueFrom` needs each resource supplied by hand locally | we don't use `valueFrom`; secrets come from `DATABRICKS_SECRET_*` at runtime (step 6) |
| A second `X-Forwarded-Email` gets a 401 | the app refuses a request naming more than one person | send none yourself; the proxy adds yours |
| The agent's experiment has no traces, and its logs show `Failed to send trace to MLflow backend ... storage.cloud.databricks.com ... Connection refused` | Free Edition apps can't reach the storage host MLflow uploads trace bodies to | nothing to fix in code; read traces under `agentbricks dev` (step 12) |
| *Tracing: None declared* on the agent's page | `agent.toml` has no `[tracing]` | `agentbricks tracing bind` and redeploy (step 8) |
| A dispatch stays *running* after an agent redeploy, its claims *in progress* | the redeploy restarted the agent, and the dispatcher runs inside it | start a new dispatch: the app marks the old run *The agent stopped answering* and works the stranded claims (step 13) |
| `agentbricks doctor` fails `project_metadata: ... .agentbricks/project.toml` missing | that file records the template `agentbricks init` used; these agents weren't made from one, and `.agentbricks/` is git-ignored | nothing; the other 7 checks are the ones that matter |
| An evaluation's *Judge's grade* is empty for some claims, and the app's logs show `ai-gateway ... 429 Too Many Requests` | the Gateway rate-limited the judge's calls past its retries | those claims are left out of the average; if it keeps happening, lower `MAX_CALLS_AT_ONCE` in `backend/grading.py` |
| `test_shared_code.py` fails | one folder's copy of shared code changed | copy the change to the other folders (see *Code shared between folders*) |

