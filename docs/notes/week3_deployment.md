# Week 3: the shortest path to UnderCover on AWS

Week 3's AWS labs build on each other, and each one deploys again what the one before it
deployed. Day 2 Lab 2 puts the app on Lambda behind a Gateway and its Policy. Day 3 does that
again and adds the context layer and the Memory. Day 4 Lab 2 and Day 5 Lab 1 bring back all of
Day 3's pieces with one call each, from `labs/week3day4_aws.py`, and then deploy the agent.

![UnderCover on AWS: the app and the context layer on Lambda, the AgentCore Gateway with its Policy and Identity, the claim agents on AgentCore Runtime with their Memory, and Supabase](undercover-architecture-aws.png)

So to get the app, the Gateway, the context layer and the agent running on AWS, you only need
**one deploy notebook**. The other notebooks teach you how each piece works. They don't set up
anything the final notebook needs.

## The short path

| # | Notebook | Why | When to run it |
|---|---|---|---|
| 1 | `labs/week3day1.ipynb` | Sets up the AWS account, MFA, budget, the `undercover` IAM user and `aws configure` in us-east-1 | Once, unless it's already done |
| 2 | Install the AgentCore CLI (Day 4 Lab 1, "Before you start") | `npm install -g @aws/agentcore@1.0.0-rc.5`, then move `runtime/` and `agentcore/` to the root (done, `a8f59db`) | Once |
| 3a | `labs/week3day4_lab2.ipynb` | Deploys the app, the context layer, the Gateway, the Policy, the Memory and the **claim agent** on Runtime, and points the app at the agent | If the product has the Day 4 build (RUNTIME) |
| 3b | **or** `labs/week3day5_lab1.ipynb` | Everything 3a does, plus the **Copilot** on a second runtime with its own Memory | If the product has the Day 5 build (COPILOT) |
| 4 | Teardown: Part 6 of `week3day4_lab2`, **or** `labs/week3day5_lab2.ipynb` after 3b | Deletes everything and checks what's left | Every time you finish |

Run 3a or 3b, not both. Each one takes about 15 to 20 minutes in total. Most of that is the
`agentcore deploy` (7 to 10 minutes) and creating the Memory (about 2.5 minutes).

You don't need to run Day 4 Lab 1 itself. Its only job for the later labs was the CDK
bootstrap, and `agentcore deploy` creates the bootstrap if it's missing. Day 5 Lab 1 relies on
exactly that.

## What you can skip for the deployment

| Notebook | What it does | Why it isn't needed |
|---|---|---|
| `week3day2_lab1.ipynb` / `free` | Guardrail against hidden instructions, run locally | Teaches the check. It deploys nothing |
| `week3day2_lab2.ipynb` | App on Lambda, Gateway, Policy (built step by step) | `aws.deploy_app()` and `aws.create_gateway()` do the same in Day 4 and 5 |
| `week3day3.ipynb` | Day 2 again, plus the context layer and the Memory | `aws.deploy_context()` and `aws.create_memory()` do the same. It's still useful to check the CONTEXT build (below) |
| `week3day4_lab1.ipynb` | A small hello-world agent on Runtime, sessions, pause and resume | Teaches Runtime. The UnderCover agent is deployed by 3a or 3b |
| `*free.ipynb` | The Render route | Only if you aren't using AWS |

These notebooks are still the best way to *understand* the Gateway, the Policy, the Memory and
Runtime. Read them, or run them once if you have the time. Just don't treat them as setup steps.

## Inside the deploy notebook

Both 3a and 3b follow the same steps:

1. `npm run build` builds the dashboard
2. `aws.deploy_app(env)` puts the app on Lambda with a public Function URL
3. `aws.deploy_context()` puts the context layer on Lambda with an IAM Function URL
4. `aws.create_gateway(app_url, context_url, API_KEY)` creates the Gateway with both targets and the API key in AgentCore Identity, and enforces the Policy (no payment over $1,000)
5. `aws.create_memory()` creates the agent's Memory (Semantic and Summary)
6. It writes the secrets and settings to `agentcore/.env.local`. Then, in a terminal, `npm ci --prefix agentcore/cdk` once and `agentcore deploy`
7. It lets the app's role invoke the runtime, and sets `UNDERCOVER_AGENT_RUNTIME` (and in 3b `UNDERCOVER_COPILOT_RUNTIME`)
8. `npm run seed`, then use the deployed dashboard

Every helper creates what's missing and updates what's there. If a cell fails, fix the cause
and run it again.

## What gets packaged

You never make a zip by hand. The helpers and `agentcore deploy` build each package, but it
helps to know what goes in each one when a deploy fails.

| Piece | Built by | What's in it | Runs as |
|---|---|---|---|
| The app | `aws.deploy_app()` → `build/lambda.zip` | The `server` group's packages for Linux x86_64 and Python 3.12, with `backend/` (from `src/undercover/backend`), `data/` and `dashboard/dist/` (from `src/undercover/dashboard/dist`) side by side at the top, tests left out | Lambda, handler `backend.main.handler`, public Function URL, `DATABASE_URL` (port 6543), `VITE_SUPABASE_URL` and `UNDERCOVER_API_KEY` |
| The context layer | `aws.deploy_context()` → `build/context.zip` | The `context` group's packages for Linux x86_64 and Python 3.12, with `context/` (the seven files and the server's code), tests left out | Lambda, handler `context.server.handler`, `AWS_IAM` Function URL, no environment variables |
| The agent | `agentcore deploy` (the CDK stack in `agentcore/cdk`) | The stack stages `runtime/main.py`, `src/undercover/agent/` (tests left out) and a `pyproject.toml` it writes from the `runtime` group's locked versions into `agentcore/.cache/source`. The CLI then builds the CodeZip and installs the packages | AgentCore Runtime, entry point `main.py`, with the credentials from AgentCore Identity and the settings from `agentcore/.env.local` |

Each package helper does the same four things: `uv export --only-group <group>`, then
`uv pip install --target build/<name> --python-platform x86_64-manylinux2014 --python-version 3.12 --only-binary :all:`,
then it copies the folders in and zips them. The app's zip is about 20 MB; Lambda takes up to
50 MB uploaded directly. `build/` and `agentcore/.cache/` are ignored by git.

Two things the packages rely on:

- **The groups must exist in `pyproject.toml`.** `server`, `context` and `runtime` are all
  there now; the helpers fail at `uv export` without them.
- **The runtime's permissions are tied to names.** `runtime/policy.json` lets the agent call
  only a Gateway named `undercover-gateway-*` and use only a Memory named `undercover_memory-*`.
  If you rename either in `week3day4_aws.py`, the agent on Runtime is refused.

## What you need installed

- `uv`, which the package helpers run to export and install the Linux packages
- Node and npm (a version `package.json`'s `engines` allows), for `npm run build`, the CDK
  project and the AgentCore CLI
- The AWS CLI, configured in us-east-1 by `week3day1.ipynb`

## Trying a build before the agent is on Runtime

3a and 3b need the RUNTIME build, which this repo now has. Before it, with CONTEXT built but
not RUNTIME, you could still try it on AWS with `labs/week3day3.ipynb`. It deploys the app and the context layer, creates the
Gateway and the Memory, and runs the agent on your laptop against them, signed with your IAM
user. Its Part 6 deletes the AgentCore pieces and keeps the two functions, which 3a updates in
place later. Use it as a check of the CONTEXT build, not as a step on the short path.

## Before you run it in this repo

These are the gaps between the notebooks and this repo as it stands.

1. **The product must have the build the notebook expects.** This repo is at the RUNTIME build
   (Week 3 Day 4) and the COPILOT build (Week 3 Day 5), so 3a and 3b can both run: it has
   the `context` dependency group and `context/server.py`, `agent/entrypoint.py`, the
   Copilot's `agent/copilot/entrypoint.py` and `runtime/copilot.py`, and the `runtime`
   dependency group that `agentcore/cdk` exports. There are two ways to get there:
   - build them: copy `labs/week3day3_product_CONTEXT.md` and then `week3day4_product_RUNTIME.md`
     into `docs/`, and plan and implement each one
   - or commit your work and run `git checkout week3day4-end` (or `week3day5-end`), then
     `uv sync` and `npm install`. Ed's branches use the root layout, so on them
     `labs/week3day4_aws.py` from `main` (point 2) would look in the wrong folders.
2. **`labs/week3day4_aws.py` uses this repo's layout.** `deploy_app()` packages
   `src/undercover/backend` and `src/undercover/dashboard/dist`, and puts them at the top of
   the zip as `backend/` and `dashboard/dist`, beside `data/`. The Lambda handler stays
   `backend.main.handler`. The CDK stack copies `src/undercover/agent` (`3b5b166`).
3. **Model keys: Groq.** `agentcore/agentcore.json` declares the credential `GROQ_API_KEY`,
   and both deploy notebooks check for `GROQ_API_KEY` and write
   `AGENTCORE_CREDENTIAL_GROQ_API_KEY`. Outside these notebooks, the check for hidden
   instructions runs on OpenRouter. If `MODEL_NAME` is set in `.env`, the notebooks pass it
   to the runtimes too (the CDK stack lists it in `SETTINGS`), and then every model call,
   the check included, runs on that Groq model. The COPILOT build adapted the same way: its
   brief names `OPENROUTER_API_KEY`, but on Runtime the Copilot runs on `MODEL_NAME` on Groq.
4. **`.env` needs** `DATABASE_URL` (Supabase), `VITE_SUPABASE_URL` and `UNDERCOVER_API_KEY`,
   plus the model key. The notebook uses Supabase's transaction pooler (port 6543), which the
   app on Lambda and the runtimes share.
5. **CLI version.** The labs were recorded on `@aws/agentcore@1.0.0-rc.5`. 1.3.0 is what's
   installed here, and it works with Lab 1's project. If a deploy fails in a way the notebook
   doesn't describe, try rc.5.
6. **The AWS emulator** can show that `agentcore deploy` works, but it can't run the agent
   (see `tools/aws-emulator-setup.md`). For a working end-to-end deployment, use real AWS.

## Cost and teardown

Lambda stays within the free allowance. The Gateway, Policy, Memories and secrets cost a
fraction of a cent while they exist. Runtime charges only while a session works, so a swarm
costs about a cent. The CDK bootstrap's KMS key costs $1 a month until you delete it, which
`aws.delete_bootstrap()` does. Run `uv run monitor.py` to watch your spend.

At the end of every session, run the teardown (step 4). Day 4's teardown keeps the two Lambda
functions unless you set `DELETE_THE_FUNCTIONS = True`. `week3day5_lab2.ipynb` deletes
everything and runs the three checks.
