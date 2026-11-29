# Plan: an improver for the claim agent, and handlers who sign in

Built from `docs/IMPROVE.md`, within `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and `docs/BRAND.md`, on top of the product described in `docs/STATUS.md` (the swarm build, `docs/PLAN_SWARM.md`).

SIDENOTE (from the brief): For consistency with the course, please read `labs/week2day5.ipynb` and build the judge, the configuration's versions and the improver in the same style as the lab. Where the lab and this brief differ, follow the brief. Include this sidenote in your plan too.

## What this build does

The scoreboard shows how well the claim agent does, but improving it is still slow work done by hand. This build puts the lab's improvement loop into the product, run by handlers who now sign in:

- **The claim agent's configuration in versions:** its instructions, model and reasoning effort, with every run recording the version it used.
- **A judge** (Jev, through OpenRouter) that grades each evaluated claim's explanation against the handler's reason.
- **The improver**, a sixth part of the agent. It follows a recipe: read the results, propose a change, wait for a handler's approval, run the evaluations, then propose a better recipe. The backend keeps or rolls back each version by the business's rule, on the held-out set, within a spending limit for each round.
- **Sign-in** through Supabase Auth, with the backend checking the handler on every action, and only senior handlers able to run the improver or change settings.
- **A Settings page and a Configuration page**, and a dashboard brought up to the look of enterprise software.

## Before we start

- **Providers: Groq for the agents, OpenRouter only for the judge (decided).** The brief builds on Ed's build, where everything runs on OpenRouter with GPT-6 Luna. As for the swarm, ours stays on Groq:
  - Version 1 is the claim agent as it is today: `qwen/qwen3.8-27b` on Groq, with no reasoning effort set, which the notes say to record as `default`.
  - The judge has no Groq equivalent, so it calls Jev on OpenRouter's Decisions endpoint with `OPENROUTER_API_KEY`, which is already in `.env`. Its cost comes from the judge's response, as the brief says.
  - **Cost.** Groq reports tokens, not a cost, so every call is priced from its tokens and the models allowed file (below). The backend does the pricing, because it owns that file. That replaces `PRICES` in `agent/harness.py`. The brief's "OpenRouter's `usage.cost`" for the improver becomes "priced from its tokens".
  - "The credit limit on our OpenRouter key" now covers the judge only. Groq has no per-key credit limit, so the round's spending limit in code is the only cap on Groq spending. Groq's console has a spend alert you can set as well.
- **The models allowed (`data/models.json`, new).** Groq's published prices, in dollars per million tokens, to be checked on Groq's models page when this is built:

  | Model | Reasoning efforts | In | Out |
  |---|---|---|---|
  | `qwen/qwen3.8-27b` | `default` | 0.80 | 4.00 |
  | `openai/gpt-oss-120b` | `low`, `medium`, `high` | 0.15 | 0.60 |
  | `openai/gpt-oss-20b` | `low`, `medium`, `high` | 0.075 | 0.30 |

  `default` means no reasoning effort is sent. I'll check which efforts Groq accepts for each model in Phase 2, with one tiny request each, and change the table if they differ.
- **The improver's model: `openai/gpt-oss-120b` at `medium` on Groq** (for your review, decision 1). The brief says GPT-6 Luna at medium: a reasoning model, used at more effort than the claim agent. On Groq the closest match is GPT-OSS 120B at medium. It's also about a fifth of Qwen's price.
- **The spending limit for each round needs a Groq-sized value** (for your review, decision 2). The lab's limit is $0.50, sized for GPT-6 Luna at $0.10/$0.50. A round evaluates at least 75 claims: three runs of 25, plus up to three first runs. On Qwen at $0.80/$4.00, a claim may cost several cents, so $0.50 would refuse a round's first evaluation. The swarm's live runs never happened, so we haven't measured a real cost per claim on Qwen yet.
- **The live runs need a paid Groq tier, the Supabase Auth setup and two MCP servers.**
  - Groq's free tier allows 8,000 tokens a minute and 200,000 a day, about five claims. One round needs 75 to 150 claims.
  - The lab's last section, "Setting up for the product", isn't done yet. `.env` has no `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` or `HANDLER_PASSWORD`, and the handlers need adding as users in Supabase Auth, with sign-ups turned off.
  - The Playwright and Supabase MCP servers need connecting.
  - Phases 1 to 7 need none of these: everything there runs on stand-ins. Phase 8 checks each one first, and stops to ask you if one is missing.
- **References to Ed's build that don't match ours:**
  - `docs/CODE_STANDARDS.md` has no rules numbered 7, 13 and 14 as the brief counts them. I read "rule 14" as the section "Agent instructions", and "rules 7 and 13" as the agent's structure rule and the rule on external services. Phase 8 updates those.
  - There's no `test_the_agent_cant_read_the_scoreboard` and no `SignOffForm.tsx`. Ours are `SignOff` in `dashboard/src/ClaimPanels.tsx`, and a new structure test in Phase 4.
  - Our agent's service already has the one-run `threading.Lock`, `run_lock`. The notes' advice about it applies as written.
- **`data/evals/`:** the brief allows opening it, to store each label's `reason` and `reference` for the judge and the improver.

## How it follows the lab, and where it doesn't

The judge's questions and rubric, the configuration and its versions, the rule (`compare` and `keep_or_roll_back`), the improver's four tools with the lab's names, the first recipe, `HumanInTheLoopMiddleware` and `difflib` diffs are all as `labs/week2day5.ipynb` has them. Where the brief differs, the brief wins:

| The lab | This build, following the brief | Why |
|---|---|---|
| Versions, recipes and the scoreboard are Python lists | Versioned records in the backend's database | They outlive a process, and the backend applies the rule |
| `judge()` is called by the notebook after each run | `backend/judge.py` grades an evaluation's claims in parallel as part of finishing it, with a 10-second timeout and the SDK's retries off | The backend holds the handlers' reasons, so the held-out set's never leave it. Finishing stays under 20 seconds, inside the agent's 30-second client timeout |
| The letter is the grade with the highest probability | The same, never the score rounded; an undecided claim is an F without asking; a claim the judge couldn't grade is left out of the average | The brief |
| `propose_change` saves a version as soon as it's called, behind `HumanInTheLoopMiddleware` | The same middleware pauses it, but the pause is recorded in the backend and shown on the Improvement page; a proposal outside the models allowed goes straight back to the improver | Handlers approve on the dashboard, not in a notebook |
| `run_evaluation` runs the dispatcher in the notebook and the code decides | The tool asks the agent's service's own dispatcher for three evaluations of the version under test (in a fresh `contextvars.Context`), and the backend gives the verdict | The rule, the scores and the spending live in the backend |
| `BUDGET` covers evaluations only, checked once | The round's limit covers the improver's calls, every evaluation including the first ones, and the judge; it's checked before each evaluation (the estimate) and before each claim starts | The brief |
| `InMemorySaver` for the improver | `PostgresSaver` of its own on Supabase, `durability="sync"`, a new thread for each round | A round waiting for approval survives a restart |
| GPT-6 Luna at `medium`, on OpenRouter | `openai/gpt-oss-120b` at `medium`, on Groq | Decided: Groq for the agents |

## Layout

### Backend

| Module | Holds |
|---|---|
| `backend/auth.py` (new) | The sign-in check: `PyJWKClient` on `{VITE_SUPABASE_URL}/auth/v1/.well-known/jwks.json`, audience `authenticated`, the handler found by the token's email. Two dependencies: `SignedIn` (any handler) and `Senior` (a handler who can sign off over the limit, or a 403 saying why). `GET /api/me` gives the signed-in handler |
| `backend/settings.py` (new) | The platform's settings and models allowed, read from the database, with `update_setting` recording who and when. `get_settings`, `change_setting`, `list_models`. Every other module reads settings through it, `approval_limit` included |
| `backend/configuration.py` (new) | The claim agent's configuration and the improver's recipe, as versions: `get_current_configuration` and `get_configuration_version` (no scores, for the claim agent), `list_configuration_versions` (with held-out scores, for the dashboard), `get_recipe`, and the diffs, worked out with `difflib` |
| `backend/judge.py` (new) | The one call to OpenRouter's Decisions endpoint, at `OPENROUTER_URL` (default `https://openrouter.ai`), passed as `server_url` on each call; the lab's questions; `grade_claims(rows)` in parallel |
| `backend/rule.py` (new) | Keeping or rolling back a version: `compare` and `keep_or_roll_back` from the lab, as plain functions with no tables, like `scoring.py` |
| `backend/rounds.py` (new) | The improver's rounds: starting, stopping, recording their stages and proposals, the improver's view (`read_results`), the spending checks, the verdict, and the approval routes that hand decisions to the agent's service |
| `backend/runs.py`, `backend/evaluations.py`, `backend/scoring.py` | Runs record their configuration version and their round; finishing an evaluation grades it and marks it stopped if the limit cut it short; the scoreboard adds the grade and the judge's cost |
| `backend/claims.py` | A sign-off records the signed-in handler; the limit comes from `settings` |
| `backend/usage.py` | Prices each model call from its tokens and the models allowed; records the improver's calls with its round |
| `backend/agent_service.py` | Adds `start_round`, `stop_round` and `decide_proposal`, which raise `AgentBusy` or `AgentUnavailable` as the starts do |
| `backend/seed.py`, `backend/tables.py`, `backend/models.py` | New tables, seeding from `data/settings.json`, `data/models.json`, `backend/instructions/claim.md` and `backend/instructions/recipe.md`, the handlers' emails, and the labels' reasons and references |

### Agent

| Module | Holds |
|---|---|
| `agent/improver.py` (new, the sixth part) | The improver: `create_agent` on Groq with the four tools, `HumanInTheLoopMiddleware` on the two propose tools, `ModelCallLimitMiddleware` for its calls in a round, a check that sends a proposal outside the models allowed back to it, parallel tool calls off, its own `PostgresSaver`. `start_round`, `resume_round` |
| `agent/improver_api.py` (new) | Every call the improver makes to the backend, apart from `agent/api.py`, so the claim agent's client still has no way to the scores or the handlers' decisions |
| `backend/instructions/improver.md` (new) | The improver's instructions, written as goals, wrapping the recipe |
| `agent/harness.py` | Builds each claim agent from the run's configuration version (or the current one for a claim worked alone), with its model and effort; `PRICES` goes |
| `agent/dispatcher.py`, `agent/tracing.py` | A claim in a round's evaluation is tagged with the round too; the improver's work goes in one session per round |
| `agent/service.py` | `POST /rounds`, `POST /rounds/{id}/stop`, `POST /rounds/{id}/decisions`; the run lock now names what's running; an evaluation started by the improver runs inside its stretch of work |

### Dashboard and end-to-end tests

| File | Holds |
|---|---|
| `dashboard/src/auth.ts` (new) | The one Supabase client (`@supabase/supabase-js`, `signInWithPassword`, the session, sign-out), from `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` |
| `dashboard/src/SignIn.tsx` (new) | The sign-in page |
| `dashboard/src/api.ts` | Sends the session's access token with every request; the new calls |
| `dashboard/src/Configuration.tsx` (new, replaces `Instructions.tsx`) | The current version, every version with its held-out scores, and any version's diff |
| `dashboard/src/Improvement.tsx` (new) | Start or stop a round, its stage as it happens, the proposal waiting with its diff and approve or reject, the rounds, the chart and the recipe's versions |
| `dashboard/src/Settings.tsx` (new) | The settings, editable by a senior handler, the models allowed, and the appearance |
| `dashboard/src/ui/` (new) | Shared pieces: `PageHeader`, `ConfirmDialog` (a native `<dialog>`), `StatusBadge`, `DiffView`, `States` (loading, empty, error), `Chart` (SVG) |
| `e2e/auth_stand_in.py`, `e2e/judge_stand_in.py` (new) | Stand-ins for Supabase Auth (signs tokens with its own key, serves the JWKS, the password grant and CORS) and for the Decisions endpoint |

## Design choices

### Sign-in

- **The dashboard** signs in with `supabase.auth.signInWithPassword` in `auth.ts`. `App` shows `SignIn` until there's a session. The header shows the handler's name and a Sign out button, and every request through `api.ts` carries `Authorization: Bearer <access token>`.
- **The backend** checks the token in `backend/auth.py` with PyJWT's `PyJWKClient` (cached; it fetches the keys once and on an unknown key id) and `jwt.decode(..., audience="authenticated")`. It finds the handler by the token's `email` claim in a new `email` column of `handlers`. There's no Supabase secret, since the project signs with asymmetric keys. `pyjwt[crypto]` goes in the main dependencies with `uv add "pyjwt[crypto]"`.
- **Which routes need a handler**, as FastAPI dependencies, so a route can't forget:
  - `SignedIn`: `start_dispatch`, `start_evaluation`, `sign_off_claim`, `run_agent`.
  - `Senior`: `start_round`, `stop_round`, `decide_proposal`, `change_setting`.
  - The service's own writes under `/api/runs`, `/api/claims/{id}/...` and the new `/api/rounds/...` stay open until Week 3, as the notes say.
  - A `Senior` refusal is a 403 saying why: "Marcus Oyelaran can't sign off payouts over the limit, so can't approve the improver's changes". The page says the same before anyone tries.
- **A sign-off** takes no body: it records the signed-in handler. `SignOffIn` and `list_handlers` go, once nothing calls them.
- **The handlers' data:** Marcus Oyelaran and Priya Raman get `can_approve_over_limit: false` in `data/handlers.json`.
- **Settings in one name each:** `VITE_SUPABASE_URL` for both the dashboard and the backend (one setting, one name). Vite reads `.env` from the repo root for `npm run dev` only (`envDir` in `dashboard/vite.config.ts`, which Vitest shares, so the unit tests set their own values).

### Settings and the models allowed

- `data/settings.json` (new) holds the lab's values:
  - objectives: accuracy 0.6, grade 1.0
  - noise: accuracy 0.1, grade 0.15, cost per claim 0.15, time per claim 0.15
  - tolerance: accuracy 0.1, grade 0.15, cost per claim 1.0, time per claim 0.25
  - the spending limit for each round (decision 2)
  - 25 claim agents at once for the improver's evaluations
- The approval limit is seeded from `data/company.json`. `data/models.json` holds the models allowed.
- The existing `settings` table holds them as JSON, and a new `setting_changes` table records who changed what and when.
- `approval_limit(db)` reads the setting. A decision is checked against the limit when it's recorded, so a new limit applies to the decisions recorded after it.
- The Settings page shows every setting to every handler, and a form to a senior handler, with a confirmation before saving. The models allowed are read only, and the appearance (light, dark or the system's) is kept in `localStorage` and applied as `data-theme` on `<html>`.

### The configuration's versions and the recipe's

- `config_versions`: version, instructions, model, reasoning effort, reason, proposed by (`seed` or `improver`), approved by and when, created at.
- The current version is a setting (`current_config_version`), changed only by a kept verdict.
- `recipes` is the same shape: version 1 is the lab's recipe, in `backend/instructions/recipe.md`, and the current recipe moves when a handler approves a new one.
- `runs` gains `config_version` and `round_id`. A dispatch, and an evaluation started on the Scoreboard, use the current version. A round's evaluations use the version under test.
- **The claim agent** fetches its run's version with `get_configuration_version` (`agent/api.py`), which holds no scores, and the harness builds its model from it. A claim worked alone (Run agent, `uv run -m agent CLM-1001`, a resume) uses the current version. A resume uses the version the claim was started under, which `claims` records.
- **The Configuration page** replaces Agent instructions: the current version in full, every version with its held-out averages and its verdict, and a diff of any version against the one before. The diffs come from `difflib.unified_diff` in the backend, as lines marked added, removed or unchanged, and `DiffView` draws them.

### The judge

- `backend/judge.py` makes the one call:

  ```python
  client.alpha.decisions.create(
      model=JEV, state=..., questions=QUESTIONS,
      server_url=OPENROUTER_URL, timeout_ms=10_000, retries=None,
  )
  ```

  The state is the handler's decision, reason and reference beside the agent's decision, reason and section. The questions are the lab's, its `grade` (score) and the two `noul` checks. The SDK's retries are turned off; I'll check the right value for "off" in the installed SDK.
- `grade_claims` runs the calls in a `ThreadPoolExecutor`. An undecided copy gets an F without a call. A call that fails or times out leaves its claim ungraded.
- `grades` table: claim, score, letter (the most likely level), the two checks as probabilities, cost.
- **When it runs:** `finish_run` grades an evaluation's claims before it answers, so the scoreboard is complete when the run is.
- **The scoreboard** adds the average grade (over graded claims only; no grade if none were graded) and the judge's cost, apart from the claim agent's. An evaluation's page shows each claim's letter and score, with "Same grounds: yes/no" and "Same section: yes/no", showing yes when the probability is 0.5 or more.

### The improver and its rounds

**A round's stages**, recorded in `rounds.stage`:
1. **First evaluations**, if the current version lacks one evaluation-set and two held-out runs from rounds. Shown as 1, 2 or 3 of 3.
2. **The improver working.**
3. **A change waiting for approval**, with its diff, and the model and effort before and after.
4. **Evaluations**, 1, 2 or 3 of 3.
5. **The verdict.**
6. **A recipe waiting for approval.**
7. **Finished or stopped.**

A round also records its recipe version, a snapshot of the settings at its start (so later changes don't touch it), the version it tried, the improver's reason, the held-out scores before and after, the verdict and why, each proposal with who approved or rejected it and when, and its cost.

**The flow, between the dashboard, the backend, the agent's service and the improver:**
1. A senior handler presses Start round. `start_round` (backend, `Senior`) asks the service, which takes the run lock, creates the round through the backend with a new thread id, and in the background:
   - runs any first evaluations, through the dispatcher, each recorded with the round
   - starts the improver on the round's thread, with the recipe in its instructions

   The service answers at once, or with a 409 naming what's running.
2. The improver calls `read_results`, then `propose_change`. Before the call reaches `HumanInTheLoopMiddleware`, an `after_model` check in `agent/improver.py` sends back a proposal outside the models allowed, as a tool message, without a handler seeing it. LangChain runs `after_model` hooks in reverse order, so the check goes after the middleware in the list; I'll confirm the order in a test. The middleware's interrupt ends the stretch of work. The service records the proposal with the backend (stage 3) and releases the lock.
3. A senior handler approves or rejects it on the Improvement page, after a confirmation, with a reason for a rejection. The backend hands the decision to the service with the handler (409 if something is running). The service records the decision and the handler with the backend, takes the lock, and resumes the improver with `Command(resume={"decisions": [...]})`.
   - On approve, the tool runs and the backend records the new version as a candidate. Nothing about it takes effect before then.
   - On reject, the improver gets the handler's reason, and may propose again.
4. The improver calls `run_evaluation`. The backend refuses it if the estimate is over what's left of the limit. Otherwise the service runs the three evaluations of the candidate in the same stretch of work (never refused by the lock it holds), in a fresh `contextvars.Context`. Each evaluation's claim agents are tagged with the round. The backend then gives the verdict by the rule, on the average of the candidate's two held-out runs against the current version's scores. A kept version becomes current.
5. The improver proposes a recipe, which waits for approval in the same way. On approve, it becomes the current recipe; on reject, the reason goes back. Then the improver ends, and the round is finished.
   - A round in which the improver proposes nothing finishes with no version tried.

**Stopping.** A senior handler can stop an open round. The backend marks it stopped, then refuses anything the round records (a 409), and tells the service. The service starts no more claims or model calls for it: the dispatcher's `add_run_claim` is refused, so no claim starts, and the improver's next tool call is refused. The service lets go of the lock when the work in hand ends. At startup, the service marks any open round that isn't waiting for a handler as stopped, as it does runs.
- A round stopped before its verdict leaves the current version as it was. One stopped after its verdict keeps it.
- A round waiting for approval survives a restart: its checkpoint is on Supabase, and the backend still shows its proposal.

**The improver's view (`read_results`).** The backend builds it, so no other part of the agent can reach the handlers' decisions:
- the current version and its averaged scores on both sets
- from its latest evaluation-set run, the wrong claims and the five right ones with the lowest grades, each with the handler's decision, payout, reason and reference beside the agent's, the judge's grade and the two checks
- the earlier rounds
- the round's objectives, noise, tolerance and the rule
- what's left of the spending limit, and the models allowed

From the held-out set it gets the scores only. A test checks that no held-out claim id or reason appears in it.

**A version's scores** are the averages of the whole-set evaluations that rounds ran on it, worked out in `backend/rounds.py` from runs with a `round_id`. Scoreboard evaluations don't count.

**The rule**, in `backend/rule.py`, is the lab's, with the brief's additions:
- cost and time are compared as fractions of the old value, and accuracy and the grade as differences
- a version is rolled back if it has no grade
- it's rolled back if its evaluations were stopped or couldn't be afforded

**The improver's instructions** (`backend/instructions/improver.md`) are written as goals: improve the claim agent's configuration within the business's rule. They say what the claim agent works from:
- its instructions, with the contents of the policy wording and the claims manual
- the claim, the policy and the customer's earlier claims
- its tools for searching and reading sections and working out a payout

They also say that a change never names a claim, and they wrap the recipe, which is data and may be a list of steps.

**Framework built-ins:**
- `create_agent`, with `HumanInTheLoopMiddleware(interrupt_on={"propose_change": ..., "propose_recipe": ...})`
- `ModelCallLimitMiddleware(thread_limit=...)` for the cap on the improver's calls in a round
- parallel tool calls off, through a `wrap_model_call` middleware that sets `model_settings={"parallel_tool_calls": False}`, which `create_agent` passes to `bind_tools`. Groq accepts the parameter.
- `PostgresSaver` on the process's pool, with a saver of its own
- `Command(resume=...)`

### Spending

- **What a round has spent** is the improver's calls, recorded with its round, plus every evaluation run in the round, the claim agents and the judge.
- **The estimate before an evaluation** is its claims times the highest cost per claim seen so far for its model. For a model with no runs yet, it's the current model's, scaled by the larger of the ratios of their input and output prices. `run_evaluation` is refused when the estimate is over what's left.
- **During an evaluation,** `add_run_claim` is refused once the round has spent its limit, so no new claim starts. `finish_run` marks an evaluation with copies left unworked as stopped, and the rule rolls back a version whose evaluations were stopped.

### One thing at a time

The run lock in `agent/service.py` covers a dispatch, an evaluation, and a stretch of the improver's work. The improver's own evaluations run inside its stretch, so the lock doesn't refuse them. A start, an approval or a rejection while something is running is refused with a 409 that says what is running, such as "Round 3 is running its evaluations". While a round waits for a handler, the lock is free, so dispatches and evaluations can run.

### Langfuse

The improver's calls in a round go in one session, `round-<id>`. The claims of a round's evaluations are tagged with the run and the round.

### Students on free models

With `MODEL_NAME` set, the claim agent and the improver use that model. It's then the only model allowed, at reasoning effort `default` and a price of 0. The judge isn't called, so claims show as not graded.

### The dashboard's look

Every page gets a `PageHeader` (a title and a line saying what the page is for) and the same spacing. The rest:
- tables with numbers right-aligned in JetBrains Mono, with their units
- statuses as `StatusBadge`, a color and a word, in the brand's three-then-five order
- `DiffView`, with additions in Sea Green and removals in Raspberry, darkened in light mode and lightened in dark mode for contrast
- loading, empty and error states that say what to do next
- `ConfirmDialog` before any action that changes the agent or a setting
- fixed-height areas and kept rows, so nothing jumps as the page refreshes

The existing pages get the same header, spacing, nav and buttons, and work as they do today. The chart of each version's held-out accuracy and grade is plain SVG, with no library. The theme switch sets colors from `[data-theme]` as well as `prefers-color-scheme`.

### Windows

Nothing new is started by `npm run dev`, and the two new stand-ins run under `uv run`, as the agent's does.

## Phases

The brief asks for this order. There are more phases than usual because this brief is about twice the size of the last one.

### Phase 1: Handlers sign in

**Found while building:** npm here is Node 22.16.0, below the project's `engines` (22.22.2 or later, with `engine-strict`), so it refused to install. nvm already has 22.23.4, so the npm commands of this build run on it, and nothing was loosened. The dashboard keeps the access token in memory, updated by Supabase's sign-in events (refreshes included), so each request goes out at once.

Builds: `backend/auth.py`; the handlers' emails and `can_approve_over_limit`; `SignedIn` on the existing handler actions; the sign-off from the signed-in handler; `auth.ts`, `SignIn`, the header with the handler and Sign out; the token on every request; `e2e/auth_stand_in.py`, and every end-to-end spec signing in.

- [x] Tests: a valid token finds its handler; no token, a bad signature, an expired token, the wrong audience and an unknown email are each a 401
- [x] Tests: `start_dispatch`, `start_evaluation`, `run_agent` and `sign_off_claim` are refused without a valid sign-in, with nothing recorded
- [x] Test: a sign-off records the signed-in handler, and one over the limit is refused for Marcus Oyelaran with a 403 that says why
- [x] `data/handlers.json` has Marcus Oyelaran and Priya Raman at `can_approve_over_limit: false`, and seeding stores each email
- [x] Vitest: the sign-in form signs in and shows the dashboard, a wrong password says so, the header shows the handler and Sign out returns to the form; a held payout tells Marcus he can't sign it off and why
- [x] End-to-end: every spec signs in through the stand-in; a sign-off records the signed-in handler
- [x] `grep -rn "supabase" dashboard/src --include=*.ts --include=*.tsx` shows the client only in `dashboard/src/auth.ts` (and its tests)
- [x] `npm run check` is green with `.env` moved out of the way

### Phase 2: The configuration's versions and the Settings page

Builds: `backend/settings.py`, `data/settings.json`, `data/models.json`; the approval limit as a setting; `backend/configuration.py` with version 1 and recipe 1; runs recording their version; the claim agent built from its version; pricing in the backend; the Configuration page in place of Agent instructions; the Settings page with the appearance.

- [ ] One tiny request to Groq for each model allowed confirms its reasoning efforts; `data/models.json` matches. **Not done:** the student asked for no calls to the Groq API in this build, to keep its rate limit. `data/models.json` has the efforts from Groq's model pages (Qwen `default` only; GPT-OSS `low`, `medium` and `high`). Check them with one request each before the live runs
- [x] Tests: seeding makes configuration version 1 (`claim.md`, `qwen/qwen3.8-27b`, `default`) and recipe version 1 (the lab's recipe), and the settings from the two files
- [x] Tests: a dispatch and an evaluation record the current version; a claim agent works from its run's version's instructions, and `harness.model` builds its model and effort; `default` sends no reasoning effort. A claim worked alone, or resumed after a sign-off, uses the current version: the resume makes no model call once the decision is recorded, so it doesn't need the version the claim started under, and `claims` doesn't record one
- [x] Test: `get_configuration_version` holds no scores; the claim agent's `agent/api.py` has no function for scores, evaluations, rounds or decisions (a test of its public names)
- [x] Tests: a setting change records who and when, and is refused for Marcus Oyelaran; a new approval limit applies to the next decision recorded, not to one already held
- [x] Test: a model call is priced from its tokens and `data/models.json`, and `PRICES` is gone from the agent
- [x] Vitest: the Configuration page shows the current version, the versions and a diff; the Settings page shows every setting, lets a senior handler change one after a confirmation, tells anyone else why they can't, lists the models allowed, and switches the appearance, remembered across a reload
- [x] `npm run check` is green with `.env` moved out of the way

### Phase 3: The judge

**As built:** the judge's call is in `backend/judge.py`. Grading an evaluation is in `backend/grading.py`, which `finish_run` calls; it reads the handlers' reasons, so it joins seeding and the evaluations as their only readers. The SDK's default retries would keep going for up to an hour, so `retries=None` matters.

Builds: `backend/judge.py`; the labels' reasons and references seeded; grading as part of finishing an evaluation; the `grades` table; the grade and the judge's cost on the scoreboard and an evaluation's page; `e2e/judge_stand_in.py`.

- [x] Tests on a stub judge (patched `judge.decide`, the one function that reaches out): the letter is the most likely level, not the score rounded; an undecided claim is an F without a call; a claim the judge couldn't grade is ungraded and left out of the average; a run with no graded claims has no grade
- [x] Test: the judge's state holds the handler's decision, reason and reference beside the agent's decision, reason and section, and nothing else
- [x] Test: grading 25 claims runs in parallel and a slow call times out (a stub that sleeps), so finishing takes well under 20 seconds
- [x] Test: the judge's cost is recorded with the evaluation, apart from the claim agents' cost
- [x] Test: with `MODEL_NAME` set, the judge isn't called and claims are ungraded
- [x] Vitest: the scoreboard shows the average grade; an evaluation's page shows each claim's grade and the two checks as yes or no
- [x] End-to-end: an evaluation played out through the API is graded by the stand-in and shows its grades
- [x] `grep -rn "decisions.create\|openrouter" backend agent` shows the call only in `backend/judge.py`
- [x] `npm run check` is green with `.env` moved out of the way

### Phase 4: Rounds in the backend

**As built:** `backend/rounds.py` holds the round's lifecycle and routes. What it works from is split out by concern: `backend/rule.py` (the rule), `backend/version_scores.py` (a version's averages and the first evaluations it needs), `backend/spending.py` (what a round has spent, the estimate, and whether a claim may start) and `backend/improver_view.py` (what the improver reads). A proposal is saved by `adopt_proposal` once a handler approves it: a change as the version to try, a recipe as the current one. The rule compares with a small allowance, so a measure exactly at its noise doesn't count (0.70 + 0.10 is 0.7999999999999999 in floating point). An evaluation that leaves copies unworked now finishes as stopped, so the Scoreboard shows that too.

Builds: `backend/rule.py`; `backend/rounds.py` with the rounds, their stages, proposals, the improver's view, a version's scores, the spending checks and the verdict; the round's settings snapshot; stopping.

- [x] Rule tests with measures worked out by hand: a version kept, one rolled back on each count (missed objective, worse beyond tolerance, nothing better beyond noise), cost and time as fractions and accuracy and grade as differences, and a version with no grade rolled back
- [x] Test: a version's scores average only the whole-set evaluations its rounds ran, not the scoreboard's or `tiny` ones
- [x] Test: the improver's view holds the evaluation set's wrong and weakest claims with the handlers' reasons, and nothing from the held-out set but its scores (no held-out claim id, reason or reference anywhere in it)
- [x] Tests: an evaluation refused when its estimate is over what's left; an estimate for an untried model scaled by the larger price ratio; no claim started once the limit is spent, and the evaluation shown as stopped; a version whose evaluations were stopped rolled back
- [x] Tests: a stopped round leaves the current version as it was, and anything it then records is refused; a round keeps its settings when they change
- [x] Tests: `start_round`, `stop_round` and `decide_proposal` refused without a sign-in and for Marcus Oyelaran
- [x] `npm run check` is green with `.env` moved out of the way

### Phase 5: The improver

**As built:** stopping a round needs nothing from the service. The improver reads its round before each model call (a `before_model` hook) and ends if it's stopped, and the backend refuses whatever a stopped round records or starts. The service records a handler's answer before it resumes the improver, and refuses it with a 409 that names what's running ("Not now: a dispatch is running"). A round that can't afford its first evaluations stops. The improver's instructions are `backend/instructions/improver.md`, served with the round's recipe by `get_improver_instructions`. A round waiting for approval survives a restart because each stretch builds a new agent on the saved thread, which the whole-round test does three times.

Builds: `agent/improver.py`, `agent/improver_api.py`, `backend/instructions/improver.md`; the service's round routes; the lock naming what's running; the first evaluations; the improver's evaluations through the dispatcher; Langfuse sessions and tags.

- [x] Stub-model tests of a whole round: first evaluations run when the current version lacks them; the improver proposes, the round waits with the proposal recorded, an approval resumes it, the evaluations run with the round's tag, the verdict is recorded, the recipe waits and is approved, and the round finishes
- [x] Test: a proposal changes nothing until it's approved; a rejection's reason reaches the improver, which proposes again
- [x] Test: a proposal outside the models allowed goes back to the improver without being recorded for a handler
- [x] Test: an approval while a dispatch runs is refused, naming the dispatch, with nothing recorded; the improver's own evaluations are never refused by its stretch of work
- [x] Test: a round waiting for approval carries on after a restart (a new saver on the same in-memory store)
- [x] Test: a round in which the improver proposes nothing finishes with no version tried; stopping a round starts no more claims or model calls
- [x] Test: the improver's model calls are capped, one tool call per reply, and recorded with the round
- [x] `grep -rln "improver_api" agent` (outside the tests) shows only `agent/improver.py` and `agent/service.py`, which records an answer and stops cut-off rounds; `agent/api.py` has no scoreboard or round function (a test of its names)
- [x] `npm run check` is green with `.env` moved out of the way

### Phase 6: The Improvement page

**As built:** the page is `Improvement.tsx`, with `ProposalPanel.tsx`, `RoundsTable.tsx`, the round helpers in `rounds.ts` and the chart in `ui/Chart.tsx`. The backend gained `get_proposal_diff` (a waiting proposal against the current version or recipe), and the Configuration page's versions carry their held-out and evaluation-set scores.

Builds: `Improvement.tsx`, with the round's stage as it happens, the proposal and its diff with approve and reject, Stop, the rounds newest first, the SVG chart and the recipe's versions; `DiffView` shared with the Configuration page.

- [x] Vitest: each stage shows as the round moves (first evaluations 1 to 3 of 3, working, waiting, evaluations, verdict, recipe waiting, finished or stopped)
- [x] Vitest: a proposal shows its diff and the model and effort before and after; approve and reject each ask for confirmation, and reject asks for a reason
- [x] Vitest: Marcus Oyelaran sees why he can't start, stop or approve; the chart draws one point for each version tried
- [x] End-to-end: a signed-in senior handler approves a proposal that the test plays out through the API, and the stand-in for the agent's service receives the decision with the handler
- [x] `npm run check` is green with `.env` moved out of the way

### Phase 7: The look of the whole dashboard

**Found while building:** the end-to-end test of a setting change found a race on the Settings page. React's StrictMode runs the load twice in development, and a late reply could overwrite what the handler had typed. The load now ignores replies once it's been cleaned up.

Builds: `PageHeader`, `StatusBadge`, `States`, `ConfirmDialog` and the shared spacing on every page; the nav showing where you are; aligned tables and one button style; the theme from `[data-theme]` and the system.

- [x] Every page has a `PageHeader`, and the existing pages work as before (their tests unchanged in behavior)
- [x] Vitest: loading, empty and error states on each new page say what to do next; nothing that refreshes changes its height (fixed areas, kept rows)
- [x] End-to-end: change a setting and switch the theme, which stays after a reload
- [x] Checked in the browser at 1366×768 and 1920×1080, light and dark: no horizontal page scroll on any page, now an end-to-end test (`e2e/look.spec.ts`); numbers right-aligned with units
- [x] `npm run check` is green with `.env` moved out of the way

### Phase 8: The live runs and the documents

First, the prerequisites, each checked and reported, stopping to ask if one is missing:
- Groq on a paid tier (its rate-limit headers)
- the three new lines in `.env`, and each handler able to sign in
- sign-ups off in Supabase Auth
- the Playwright and Supabase MCP servers connected
- the spending limit set for our models (decision 2)

**Checked on 2026-11-29, without calling Groq, as the student asked:**
- Groq's tier: not checked, since that takes a request. On 2026-11-28 it was the free tier (8,000 tokens a minute), far short of a round's 75 to 150 claims.
- `.env`: `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` and `HANDLER_PASSWORD` are missing, so nobody can sign in to the real dashboard yet. `OPENROUTER_API_KEY`, `GROQ_API_KEY` and `DATABASE_URL` are set.
- The Playwright and Supabase MCP servers aren't connected in this session.

So the live runs below are on hold, and their criteria are left unticked. The documents are done.

Then, after one `npm run seed`, with `npm run dev` and the default model:

- [ ] Signed in as Dana Whitfield, two rounds from the Improvement page: the first proposal rejected with a reason, the next approved, and the rest approved. Each round shows as it happens, and afterwards the rounds show the scores before and after, the verdict and the cost
- [ ] The Configuration page shows the versions and their diffs; through Langfuse's API, each round's improver traces are in one session
- [ ] Report how far version 1's two held-out runs differed on each measure, beside the noise and tolerance
- [ ] A dispatch at N=25 on the current version; signed in as Marcus Oyelaran, a held payout can't be signed off and the settings can't be changed; signed in as Dana Whitfield, the same payout is signed off and paid
- [ ] Screenshots of every page in light and dark mode, reviewed once by a fresh subagent as a senior product designer against `docs/BRAND.md` and point 8 of the brief, and what it finds fixed
- [ ] Report what the live checks spent, on Groq and on the judge. The brief's "under $1" is for GPT-6 Luna; Qwen costs about eight times as much per token
- [x] `docs/SPEC.md` (the approval limit as a setting, the improver's view of the evaluation set, sign-in, the improver and what the team needs to see), `docs/TECH_STACK.md`, `docs/PROCESS.md`, `docs/CODE_STANDARDS.md` (the improver as the sixth part and its client, and the dashboard's Supabase client), `docs/STATUS.md` and `data/README.md` describe the product as it now is
- [ ] `npm run check` is green with `.env` moved out of the way

### Phase 9: Review before handover

Review the whole build's diff (`git diff <Phase 1's commit>^`) against `docs/CODE_STANDARDS.md`, as the PR's reviewer would, looking at least for:

- the same thing done in two places or two ways (settings read outside `backend/settings.py`, prices outside `data/models.json`, Supabase outside `auth.ts`, backend calls outside the two agent clients)
- a module holding two concerns (`rounds.py` in particular), or reaching into another
- hand-written machinery where LangChain or LangGraph has a built-in (approvals, call limits, retries)
- the claim agent able to reach scores, rounds or the handlers' decisions
- instructions that script steps (the recipe excepted, since it's data)
- dead code (`list_handlers`, `SignOffIn`, `PRICES`, `Instructions.tsx`), and parameters only tests use

Each finding and its fix goes here, under "Review before handover", then `npm run check` and the results.

- [x] Every finding fixed and written down below
- [x] `npm run check` is green with `.env` moved out of the way

## Review before handover

Reviewed on 2026-11-29: the whole diff from Phase 1's commit (`git diff e2fce09^`), against `docs/CODE_STANDARDS.md`. The settings are read only through `backend/settings.py`, prices only from `data/models.json` (no `PRICES` left in the agent), Supabase only through `dashboard/src/auth.ts`, the judge only through `backend/judge.py`, and HTTP only in `agent/api.py` and `backend/agent_service.py`. The claim agent's client has no function for scores, rounds or decisions. The approvals, the call limit and the retries are LangChain's and LangGraph's own. The improver's recipe is data and may be steps; its instructions are goals.

Findings and fixes:

1. **Dead code.** `SENIOR` in `backend/auth.py` was never used; removed. The plan's other suspects (`list_handlers`, `SignOffIn`, `PRICES`, `Instructions.tsx`) went in their phases.
2. **The answer key read in one more place than it needed.** `backend/rounds.py` counted a set's claims from the handlers' decisions; it now asks `evaluations.set_claims`, so only `seed.py`, `evaluations.py`, `grading.py` and `improver_view.py` read them.
3. **A test that checked the code's names, not its behavior.** The improver's call-limit test looked in `build.__code__`; it now builds the improver and checks its middleware and its instructions, recipe included.
4. **A misleading name.** The rounds table's `Before` showed before and after; now `BeforeAfter`.
5. **Kept, with a reason: the Python tests take about five minutes.** The round tests play out whole evaluations of 25 copies through the API, as the brief's rule needs whole sets. It's written down in `docs/STATUS.md`; faster runs would need the tests split across processes, which is a new dependency.
6. **Kept, with a reason: `rounds.py` is long.** It holds one concern, a round's lifecycle and its routes; what it works from (the rule, the scores, the spending, the improver's view) is in modules of its own.

`npm run check` with `.env` moved out of the way: green. 245 Python tests (98.4% coverage), ruff and pyright clean; 56 dashboard tests, ESLint, Prettier and tsc clean; 16 end-to-end tests.

## Decisions (taken with the student's "implement the plan")

1. **The improver on `openai/gpt-oss-120b` at `medium`, on Groq.** It's the closest match on Groq to the brief's GPT-6 Luna at medium. The alternative is Qwen, the claim agent's model, which costs about five times as much and takes only the `default` effort.
2. **The spending limit for each round.** The lab's $0.50 is sized for GPT-6 Luna. On Qwen, a round's first evaluations alone would go over it, so every round would roll back. Options:
   - seed the lab's $0.50 as the brief says, and raise it on the Settings page before the live runs (that also exercises the Settings page)
   - seed a Groq-sized value, such as $10
   I recommend the first: it keeps to the brief and is one change on the page. Phase 8 then measures the real cost per claim on Qwen before choosing the value.
3. **Pricing in the backend.** The backend prices each call from its tokens and `data/models.json`, in place of `PRICES` in the agent. Prices are then in one file, which the Settings page shows.
4. **Phase 8's live runs need a paid Groq tier.** On the free tier, Phase 8 stops after its prerequisites and we agree what to run instead, as for the swarm.
