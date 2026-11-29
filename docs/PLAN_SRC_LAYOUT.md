# Plan: the product's code in `src/undercover/`

The student asked to move the code that runs UnderCover (the backend, the agent, the dashboard and the end-to-end tests) into `src/undercover/`, to clean up the repo, now rather than after the course. Everything that works today must keep working: `npm run dev`, `npm run seed`, `npm run build`, `npm run check`, `uv run -m agent`, the deployment, and the labs still to come. Nothing about the product's behavior changes, so no reseed is needed.

The student's notes before the build: this is their own repo, not a fork of Ed's, and the import names stay the same as long as that breaks nothing. Their own change to `labs/week3day2_lab2.ipynb` (the local AWS emulator) was committed first, as `098fb5b`, before anything moved.

## The approach

**The folders move; the Python import names stay `backend` and `agent`.** `src/undercover/` is a plain folder, not a Python package. The project becomes installable (hatchling), and `uv sync` installs it in editable mode with `src/undercover/` on the path, so `import backend` and `import agent` work from anywhere: the repo root, `labs/`, uvicorn, pytest and the scripts. That keeps every name the course relies on:

| Relies on | Where | After the move |
|---|---|---|
| `backend.main.handler` | Lab 2 and Week 3 Day 3's Lambda function | unchanged |
| `backend.main:app` | `npm run dev`, Render's start command (free route) | unchanged |
| `uv run -m agent CLM-1001` | `STATUS.md`, Week 3 Day 3's lab, the free labs | unchanged |
| `from agent.entrypoint import app` | Week 3 Day 4's `runtime/main.py` | unchanged |
| `uv run -m backend.seed` | `npm run seed` | unchanged |

The alternative, a real `undercover` package with imports such as `undercover.backend.main`, would change every import and every one of those names. It would also make Day 4's runtime zip carry an `undercover/` package around the agent. It gains nothing a reader of the repo would see, so we don't take it (Decision 1).

**One place finds the data.** Today the backend finds `data/` as `backend/..`. After the move, the repo has it at `src/undercover/backend/../../../data`, while the Lambda package has `data/` beside `backend/`. A new `backend/paths.py` holds `ROOT`, the nearest folder above the backend that has `data/` in it, which holds in both layouts. `DATA` and the dashboard's build folder come from it, and `seed.py`, `db.py`, `dashboard.py` and the tests use them instead of their own `Path(__file__)` arithmetic. The dashboard's build stays beside the backend in both layouts (`src/undercover/dashboard/dist` in the repo, `dashboard/dist` in the package), so its path is still relative to the backend.

## The layout after the move

```
src/undercover/
  backend/        the FastAPI backend (import name: backend)
  agent/          the UnderCover Agent (import name: agent)
  dashboard/      the React dashboard (Vite root)
  e2e/            Playwright specs and the Python stand-ins
  conftest.py     the tests' shared fixtures (from the repo root)
```

These stay at the root:
- **Config the tools look for at the root:** `package.json`, `package-lock.json`, `pyproject.toml`, `uv.lock`, `playwright.config.ts`, `tsconfig.json`, `eslint.config.js`, `lefthook.yml`, `.gitignore`.
- **The business's and the course's folders:** `data/`, `docs/`, `labs/`, `guides/`, `setup/`, `assets/`, `context/`, `community_contributions/`, `tools/`.
- **`monitor.py`,** the course's spend monitor, which the labs run as `uv run monitor.py`.

`runtime/` and `agentcore/` arrive on Week 3 Day 4 and go to the root, where that brief and its labs expect them (Decision 3).

## Phases

### Phase 1: Move the Python code and make it importable

- `git mv backend agent e2e dashboard src/undercover/` and `git mv conftest.py src/undercover/`, so git keeps each file's history. Delete the stray root `__pycache__/`.
- `pyproject.toml`:
  - a `[build-system]` (hatchling);
  - `[tool.hatch.build.targets.wheel] packages = ["src/undercover/backend", "src/undercover/agent"]`, so the wheel's top-level packages are `backend` and `agent`;
  - `[tool.hatch.build] dev-mode-dirs = ["src/undercover"]`, so the editable install puts `src/undercover/` on the path;
  - ruff's `include`, pytest's `testpaths` and `pythonpath`, coverage's `source` and pyright's `include` and `extraPaths`, all pointed at `src/undercover/...`.
- `backend/paths.py` with `ROOT`, `DATA` and `BUILD`, used by `seed.py`, `db.py` (the SQLite default), `dashboard.py`, the e2e auth stand-in's `handlers.json` and the tests that read `data/`.
- `uv sync`, then check the editable install.

Success criteria:

- [x] `git log --follow src/undercover/backend/claims.py` shows the file's history from before the move
- [x] From the repo root and from `labs/`: `uv run python -c "import backend.main, agent.harness"` works
- [x] `grep -rn "Path(__file__)" src/undercover/backend src/undercover/e2e --include=*.py` finds only `backend/paths.py` and the instructions folders (`seed.py`, `records.py`, `rounds.py`), which sit beside their code
- [x] A test: `paths.DATA` is the repo's `data/` folder, and `paths.BUILD` is `src/undercover/dashboard/dist`
- [x] `npm run check:python`'s parts pass (ruff, pyright, pytest: 282 tests at 98.5%). The TypeScript side is fixed in Phase 2, and the pre-commit hook's globs with it
- [x] Commit

### Phase 2: The dashboard, the end-to-end tests and the tooling

- `package.json` scripts:
  - `dev:backend` reloads on `src/undercover/backend`;
  - `dev:dashboard` and `build` become `vite src/undercover/dashboard`;
  - `check:ts` points prettier, eslint and vitest (`--root src/undercover/dashboard`) at the new folders;
  - `format` points prettier there too.
- `dashboard/vite.config.ts`: `envDir` goes three levels up to the repo root, where `.env` is (`../../..`).
- `tsconfig.json`'s `include`, `eslint.config.js`'s `files` globs and `lefthook.yml`'s globs point at `src/undercover/...`.
- `playwright.config.ts`:
  - `testDir` and `outputDir` move;
  - the stand-ins start with `cwd: "src/undercover"`, so `uv run -m e2e.agent_stand_in` still finds them, and `e2e` isn't installed as a package;
  - the dashboard's dev server runs on `src/undercover/dashboard`.
- `.gitignore` entries that name `backend/`, `dashboard/` or `e2e/` folders move too.

Success criteria:

- [x] `npm run check` passes in full with `.env` moved aside (checked in parts: Python 282 at 98.5%, the server group from `src/undercover` with `--directory`, 56 Vitest, 16 Playwright): Python, the server group's import, prettier, eslint, tsc, vitest at 80%, Playwright
- [x] `npm run build` writes `src/undercover/dashboard/dist` with no warnings, with and without `.env`
- [x] The pre-commit hook runs the Python checks for a change under `src/undercover/agent/` and the TypeScript checks for one under `src/undercover/dashboard/`
- [x] `git status --ignored` shows no build output, coverage or test results left unignored by the move
- [x] Commit

### Phase 3: The deployment and the notebooks

**The server group's check.** `--only-group server` installs no project, so it runs from `src/undercover/`: `uv run --isolated --only-group server --directory src/undercover python -c "import backend.main"`. uv still finds `pyproject.toml` above that folder; this is verified, with a fallback if not.

**Notebooks.** Each edit changes only the lines that name a folder:

- `labs/week3day2_lab2.ipynb` and `labs/week3day3.ipynb`: the package copies `backend` from `../src/undercover/backend`, `data` from `../data`, and the build from `../src/undercover/dashboard/dist`. The handler `backend.main.handler`, `!cd .. && npm run build` and `uv run -m agent` are unchanged. The copy also leaves out `*.db`, since the local SQLite file would otherwise go into the package.
- `labs/week3day2_lab2free.ipynb` (Render): its build command installs only the `server` group (`uv sync --frozen --only-group server`), not the project, so `backend` wouldn't import from the repo root. Built: the start command gains `--app-dir src/undercover` (uvicorn's own option), one line in a markdown table. Checked: with that group alone, the command serves `/api/health` and the dashboard, and without the option it fails with "No module named 'backend'".
- Week 3 Day 4 and Day 5's labs name only `agentcore/` and `runtime/`, which stay at the root, and npm scripts, which stay the same. No edit.
- `labs/week3day2_lab2.ipynb` holds your emulator change, committed as `098fb5b`; the path edit goes on top of it.

**Week 3 Day 4's files** in `setup/setup_week3day4/` are the platform team's and stay as they are. Their CDK stack copies `agent/` from the repo root into the runtime's zip (`copyCode(join(root, 'agent'), …)`). When Lab 1 moves them in, that line becomes `join(root, 'src', 'undercover', 'agent')`. The plan writes this down in `AGENTS.md` (Phase 4) rather than changing a future day's files now.

Success criteria:

- [x] `npm run check:server` passes, from `src/undercover` with `--directory` (done in Phase 2, as `npm run check` needs it)
- [x] The Lambda package, built in a temporary folder exactly as the edited Lab 2 cell builds it (run from `labs/`): 20.2 MB, no `.db`, and in a clean Python 3.12 with nothing from the repo, `backend.main` loads from the package, `DATA` is the package's `data/`, and the handler answers `/api/health` 200, `/` and `/claims/CLM-1001` with `index.html`, `/api/nothing` a JSON 404. Original criterion: The Lambda package, built in a temporary folder exactly as the edited Lab 2 cell builds it, holds `backend/`, `data/` and `dashboard/dist/` and no `.db` file. Lambda's handler, run from that folder in a clean Python, answers a Function URL event for `/api/health` and serves `index.html` at `/`, and the zip is under 50 MB
- [x] The three edited notebooks (Render's free one too) are valid JSON, `nbformat` validates them, and `git diff` shows only the path lines changed
- [x] `grep` finds no `../backend`, `../agent` or `../dashboard` left in `labs/*.ipynb`
- [x] Commit

### Phase 4: The documents and the agent's instructions

- `AGENTS.md`:
  - The Folders section lists `src/undercover/` and its four folders.
  - A rule under "The builds": the briefs and Ed's branches use the old layout, so `backend/x` in a brief, a note or `git show origin/<branch>:backend/x` means `src/undercover/backend/x` here, and the same for `agent/`, `dashboard/` and `e2e/`. Import names don't change.
  - A note under Week 3 Day 4: after Lab 1 moves `runtime/` and `agentcore/` to the root, point the CDK stack's agent copy at `src/undercover/agent`.
- `README.md`'s repo map and template section.
- `docs/STATUS.md`, `docs/TECH_STACK.md` (including Deployment's package contents), `docs/CODE_STANDARDS.md` and `docs/PROCESS.md`: every path. Earlier plans (`docs/PLAN*.md`) are records of what was built at the time, and stay as they are.
- `tools/aws-emulator-setup.md` is checked for paths, and needs none.

Success criteria:

- [x] `grep -rnE "\`(backend|agent|dashboard|e2e)/" AGENTS.md README.md docs/STATUS.md docs/TECH_STACK.md docs/CODE_STANDARDS.md docs/PROCESS.md` finds only the path-mapping rule (found: that rule, the folder list under `src/undercover/` in `AGENTS.md`, and the deployment package's own layout in `docs/TECH_STACK.md`, which keeps `backend/` at its root)
- [x] `docs/STATUS.md` says how to run everything with the new paths
- [x] Commit

### Phase 5: Live checks

No reseed. On the free route (`MODEL_NAME=openai/gpt-oss-120b`), since OpenRouter isn't in use.

- [x] `npm run dev` (with `MODEL_NAME=openai/gpt-oss-120b`) starts all three, and Dana Whitfield signs in at http://localhost:5173 and sees the 26 claims, with no page errors (headless Chromium)
- [x] A claim run from the dashboard is worked and decided: CLM-1002, first step "Security check: no instructions", referred by the agent. `uv run -m agent CLM-1004` from the repo root: "approve, $186.00, paid."
- [x] Not run, since it resets the data: `npm run seed`'s module, `backend.seed`, imports and reads the repo's `data/`, and the script itself is unchanged
- [x] After `npm run build`, the backend alone on port 8000 (no Vite) serves the dashboard, and Dana signs in and sees the 26 claims, with no page errors
- [x] Commit the record of these checks

### Phase 6: Review before handover

Review the whole diff (`git diff <first commit>^ --stat -M`, then the content) against `docs/CODE_STANDARDS.md`:
- a path still computed on its own rather than from `backend/paths.py`;
- a tool config still pointing at the old folders;
- a notebook edit beyond the path lines;
- anything left at the root that belongs in `src/undercover/`.

Write the findings and their fixes below, under "Review before handover", and run `npm run check`.

- [x] Findings and fixes written below
- [x] `npm run check` green with `.env` moved aside: 282 Python tests at 98%, the server group, 56 Vitest, 16 Playwright
- [x] Commit

## Decisions for you to review

1. **Import names stay `backend` and `agent`.** This keeps the Lambda handler, Render's start command, `uv run -m agent`, Day 4's runtime and every lab's commands unchanged. The cost is that `src/undercover/` is a folder rather than a Python package, so the import names don't say "undercover". If you'd rather have `undercover.backend`, every import changes, the deployment's handler and Render's command change, and Day 4's runtime needs its zip rebuilt around a package.
2. **Editing the course's notebooks** (two notebooks, a few lines each). This is your own repo, so the edits are yours to keep; if you ever copy in a newer version of one of those notebooks from the course, change its path lines again.
3. **`runtime/` and `agentcore/` go to the root on Week 3 Day 4,** as the brief expects, with one line of the CDK stack pointed at `src/undercover/agent`. They could move into `src/undercover/` too, but that means changing the platform team's `agentcore.json` and CDK paths on the day they arrive, and the AgentCore CLI expects `agentcore/` where it is run. We'd leave that for after the course.
4. **Comparing with Ed's branches** works through the path rule in `AGENTS.md`. `git diff` between his branch and ours shows every product file as moved, so comparisons go file by file with `git show origin/<branch>:backend/x` against `src/undercover/backend/x`.

## Review before handover

The whole diff (`git diff 816f16f^ -M`): the moves are recorded as renames, and the content changes are the config, `backend/paths.py`, the path lines in three notebooks and the documents.

1. **Render's free route would have broken.** Its build installs only the `server` group, not the project, so `uvicorn backend.main:app` from the repo root couldn't import `backend`. The plan had assumed it was unchanged. Found in Phase 3 and fixed: the start command gains `--app-dir src/undercover`. Checked both ways: it serves with the option, and fails without it.
2. **A test only repeated its own expression.** One `paths` test re-implemented the folder search instead of calling the code. Removed in Phase 1; Phase 3's package build checks that layout for real.
3. **The path rule in `AGENTS.md` didn't cover the course's guides.** `guides/for_agents/AGENT_GUIDE_WEEK3.md` describes Ed's layout. Fixed: the rule names the guides too.

Checked and found nothing to fix:
- Every file that finds `data/` or the build does it through `backend/paths.py`. The instructions folders sit beside their code, as before.
- No config names the old folders: `package.json`, Vite, tsconfig, ESLint, lefthook, Playwright, `.gitignore` and `pyproject.toml`.
- The notebooks changed only their path lines (7 lines in 3 notebooks), and your emulator change, `098fb5b`, is intact under them.
- Only config, the course's folders, `monitor.py` and tool caches are left at the root.
- Moved files keep their history (`git log --follow`).
