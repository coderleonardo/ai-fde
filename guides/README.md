# Guides — a summary

Self-study briefings on the foundations the course relies on: the command line, git,
APIs, notebooks, Python, debugging and setting up a project. This page summarises what
each guide teaches, so you can see which one you need before opening it.

> These guides are Ed Donner's course material (not covered by this repo's MIT license).
> Many of them are short and link out to longer ChatGPT-written briefings; the summaries
> below cover what the guide itself says. Guides 9 and 10 mention weeks from Ed's other
> courses (Week 5, Week 6), which don't apply to this one.

## Contents

**For you (guides 1–14)**

1. [Intro](#1-intro)
2. [The command line](#2-the-command-line)
3. [Git and GitHub](#3-git-and-github)
4. [Technical foundations](#4-technical-foundations)
5. [Notebooks](#5-notebooks)
6. [Python foundations](#6-python-foundations)
7. [Vibe coding](#7-vibe-coding)
8. [Debugging](#8-debugging)
9. [LLM APIs and Ollama](#9-llm-apis-and-ollama)
10. [Intermediate Python](#10-intermediate-python)
11. [Async Python](#11-async-python)
12. [Starting your project](#12-starting-your-project)
13. [Frontend crash course](#13-frontend-crash-course)
14. [Setting up a new project](#14-setting-up-a-new-project)

**For your coding agent ([`for_agents/`](for_agents/))**

- [Guides for the coding agent](#guides-for-the-coding-agent)

**Where to start:** new to coding → 2, 3, 4, 5, 6 in order. Comfortable with Python →
9, 10, 11. Starting your own build → 12, then 14.

---

## 1. Intro

[`01_intro.ipynb`](01_intro.ipynb) — the welcome and the table of contents. The guides are
self-study, at your own pace; the one requirement is patience, because solving the hard
problems is where the learning happens. It points to student-contributed Python cookbooks
in `community_contributions/`, which isn't in this repo.

## 2. The command line

[`02_command_line.ipynb`](02_command_line.ipynb) — building confidence in the terminal:
creating folders, moving files and running commands. There's a briefing for Windows
(PowerShell) and one for Mac (Terminal). The advice: experiment, and ask an LLM to explain
any command you don't recognise.

## 3. Git and GitHub

[`03_git_and_github.ipynb`](03_git_and_github.ipynb) — source control. Covers a
foundational briefing on git, pulling the latest code, and contributing changes back
through a pull request. The first suggestion is to ask your coding agent, which has the
course's git guide (see [`for_agents/AGENT_GIT_GUIDE.md`](for_agents/AGENT_GIT_GUIDE.md)).

## 4. Technical foundations

[`04_technical_foundations.ipynb`](04_technical_foundations.ipynb) — five concepts the
whole course assumes:

- **ChatGPT vs the API.** ChatGPT is a consumer product with a subscription. The API is
  for engineers building their own products, billed per call (around $0.001 a call for a
  small model). A ChatGPT subscription doesn't include the API, because otherwise anyone
  could resell ChatGPT more cheaply.
- **Screenshots**, for sharing errors (a screenshot, not a phone photo).
- **Environment variables and `.env`**: how keys are kept out of code. The repo already
  gitignores `.env`.
- **Networking basics**: certificates, VPNs and DNS, the usual causes of connection errors.
- **APIs and client libraries**: what an endpoint is and what a client library does.

## 5. Notebooks

[`05_notebooks.ipynb`](05_notebooks.ipynb) — working in Jupyter notebooks inside the
editor. Notebooks feel "hacky" to software engineers, but they suit AI work, which is
experimental.

- **Execution order, not file order:** a variable has the value from the last cell that
  *ran*, wherever that cell is.
- **The kernel** is the Python process behind the notebook. Restarting it clears every
  variable, so you run the cells from the top again.
- Adding and deleting cells, cell output, and Markdown cells.
- **`!` runs a shell command** from a cell (e.g. `!ls`, `!pwd`).
- **`tqdm`** wraps any loop in a progress bar.

## 6. Python foundations

[`06_python_foundations.ipynb`](06_python_foundations.ipynb) — a beginner's tutorial, then
briefings on imports, functions and default arguments, strings and slicing, f-strings,
lists, dicts and sets (including `get()`), files (modes, encoding, `Path`, `glob`),
classes, and pickling and JSON. It ends with **NameErrors**: in a notebook, the usual cause
is a cell that defines the name not having been run.

## 7. Vibe coding

[`07_vibe_coding_and_debugging.ipynb`](07_vibe_coding_and_debugging.ipynb) — coding with an
LLM's help, done well:

- Put the **current date** in the prompt and ask for the **latest API versions** (LLMs
  often write code for old versions of an API).
- Ask for code that is **short and simple**; LLMs add needless checks.
- Ask **several LLMs**, or have one **verify** another's answer, or ask for **three
  variations** and pick the clearest.
- For a larger project, avoid having the LLM write 100–200 lines at once. Break the problem
  into small, independently testable steps, have the LLM write tests for each, and check
  each one yourself.
- **The golden rule: start small, work incrementally.**

## 8. Debugging

[`08_debugging.ipynb`](08_debugging.ipynb) — a survival guide built on one idea: **reproduce
the problem in 5–10 lines of code.**

1. **Recreate** the problem so it happens every time.
2. **Simplify** it down to the fewest lines that still fail. Doing this often reveals the
   cause, and you're better placed to do it than anyone else.
3. **Get help** with the short example and the **full stack trace** (as text or a
   screenshot).

It also links a briefing on exceptions, stack traces and exception handling.

## 9. LLM APIs and Ollama

[`09_ai_apis_and_ollama.ipynb`](09_ai_apis_and_ollama.ipynb) — calling models other than
OpenAI's.

- **What the `openai` library is:** a lightweight wrapper that turns a Python call into an
  HTTP request and the response into Python objects. It contains no model code.
- **Why it works for other providers:** many offer an **OpenAI-compatible endpoint**, so
  you point the same client at a different `base_url` with that provider's key. Examples
  for Gemini, DeepSeek, **Ollama** (free and local) and **OpenRouter** (one key for many
  models, simpler billing).
- **API costs**, and the trade-off of local models.
- Setup for agent frameworks with other models: the OpenAI Agents SDK (including Azure),
  CrewAI and LangGraph.

## 10. Intermediate Python

[`10_intermediate_python.ipynb`](10_intermediate_python.ipynb) — the Python features the
course uses:

1. **List and dict comprehensions.**
2. **Generators**, used because models stream their output back. Exercise: a `Book` class
   and a `BookShelf` with a generator of unique authors.
3. **Sub-classes, type hints and Pydantic** (the basis of structured outputs).
4. **Decorators** (e.g. `@tool`).
5. **Docker** (not Python, but used to run Python code and MCP servers).

## 11. Async Python

[`11_async_python.ipynb`](11_async_python.ipynb) — asynchronous code, essential for agents
that call many models and tools at once. A tutorial with examples, ending with an exercise:
write a module whose entry point runs the work in parallel with
`asyncio.run(do_a_lot_of_work_in_parallel())`.

## 12. Starting your project

[`12_starting_your_project.ipynb`](12_starting_your_project.ipynb) — three pieces of advice
for turning an idea into a build:

1. **Be a scientist.** Before architecture, scaling or deployment, answer the science
   questions: how will you measure success, what data do you have and need, and what small
   prototypes will test the techniques? Start in a notebook. For agents, resist drawing a
   big architecture diagram first; experiment instead.
2. **Embrace R&D.** "Agents, RAG or fine-tuning? Model A, B or C?" — try them: define the
   evaluation criteria, curate a dataset, and test each idea. Instinct is often wrong.
3. **Dream big, start small.** Begin with the simplest version, perfect each prompt and
   step, and build in small testable blocks.

The theme: being comfortable with uncertainty and experiments is the key skill of an AI
engineer. This is the same "measurable problem, evals first, start simple" approach as the
framework in the [root README](../README.md).

## 13. Frontend crash course

[`13_frontend.ipynb`](13_frontend.ipynb) — a seven-part series of links: modern HTML, CSS
and JavaScript; modern JavaScript; JavaScript to TypeScript; React basics; React state,
props and hooks; Next.js; and Next.js rendering models with Tailwind.

## 14. Setting up a new project

[`14_setting_up_a_project.md`](14_setting_up_a_project.md) — how to give a project of your
own the same scaffolding as this repo: a Python project and a Node project side by side,
with checks on every commit.

- A folder and `git init`; a Python project with **uv** and a Node project with **npm**.
- **Scripts** in `package.json` that run everything.
- **The checks:**

  | Check | Python | TypeScript |
  |---|---|---|
  | Formatting | `ruff format` | Prettier |
  | Linting | `ruff check` | ESLint |
  | Types | pyright | `tsc` |
  | Unit tests and coverage | pytest + pytest-cov | vitest |
  | End to end | Playwright | Playwright |

- **A pre-commit hook** with lefthook: it formats the files being committed, then runs the
  checks for the part that changed.
- **Quick reference:** `uv init --bare` / `npm init -y` to start; `uv add` /
  `npm install` to add packages (`--dev` / `-D` for tools); `uv sync` / `npm install`
  after cloning; commit `uv.lock` and `package-lock.json`, never `.venv/` or
  `node_modules/`.

This is the guide to read when using this repo [as a template](../README.md#use-this-repo-as-a-template).

---

## Guides for the coding agent

[`for_agents/`](for_agents/) holds guides written for your coding agent, so it can answer
questions about the course. You can read them too.

| Guide | What it covers |
|---|---|
| [`AGENT_COURSE_GUIDE.md`](for_agents/AGENT_COURSE_GUIDE.md) | What runs through the whole course, the three weeks, and where each day is covered. Read first |
| [`AGENT_GIT_GUIDE.md`](for_agents/AGENT_GIT_GUIDE.md) | Sharing work in a pull request, and pulling the latest code (Windows and Mac) |
| [`AGENT_GUIDE_FREE.md`](for_agents/AGENT_GUIDE_FREE.md) | The free route: the free lab for each day in Weeks 1–2, and Render in place of AWS in Week 3 |
| [`AGENT_GUIDE_WEEK1.md`](for_agents/AGENT_GUIDE_WEEK1.md) | Week 1 day by day: what the slides teach, what the labs and build are for, what to watch for, corrections to the videos |
| [`AGENT_GUIDE_WEEK2.md`](for_agents/AGENT_GUIDE_WEEK2.md) | The same for Week 2 |
| [`AGENT_GUIDE_WEEK3.md`](for_agents/AGENT_GUIDE_WEEK3.md) | The same for Week 3 |

For the course content itself, the study notes are in
[`docs/notes/summary-and-examples/`](../docs/notes/summary-and-examples/).
