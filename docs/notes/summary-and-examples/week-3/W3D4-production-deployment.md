# W3D4 — Production Deployment

> Deploying the agent to a managed runtime (AWS AgentCore Runtime), preparing it for
> production, and sending decisions back to a handler.

## Learning objectives

By the end of the day you can:

- Deploy an agent to a managed runtime in the cloud.
- Prepare an agent for production: settings, secrets and limits.
- Differentiate a managed agent runtime from containers.
- Architect an agent solution with durable execution and human in the loop.

## Key concepts

### Configuring for production

- **Settings from the environment** — the app, Gateway and Memory addresses set on the
  runtime.
- **Secrets in a vault** — keys and the database password in AgentCore Identity.
- **Who may call it** — only the app's IAM role may invoke the agent.
- **Limits** — a session ends after 60 idle seconds.
- **Logs and cost** — CloudWatch for logs, `monitor.py` for spend.

### Where the agent runs (recap)

Your own infrastructure (Lambda, ECS, Cloud Run, K8s, Render) · a managed runtime
(**AgentCore Runtime**, Google Agent Runtime, Foundry, LangSmith) · the model lab's own
harness. A managed runtime gives you **a microVM per session**, built-in memory and
identity; idle sessions end and background work can run up to ~8 hours.

### The AgentCore CLI

```bash
npm install -g @aws/agentcore@1.0.0-rc.5                 # pinned version
agentcore create --template agent-python-langchain       # a LangGraph agent + config
agentcore dev                                            # run locally
agentcore deploy                                         # zip build on Runtime
agentcore invoke --runtime agent                         # call it (or boto3 from Python)
agentcore remove all                                     # tear down
```

### Long-running work on Runtime

One session works a whole dispatch: the app's call **returns as soon as the work starts**,
the session **keeps working** until done, and the app polls (every ~2 s). Durable
execution means checkpoints live **outside** the process (Supabase), so a new session
resumes by **thread ID**.

### Sending a claim back (human in the loop, across sessions)

A payout over $1,000 pauses and saves its place; the session ends after 60 idle seconds.
Hours later the handler can **sign off** (the app pays) or **send it back** with a note; a
**new session** loads its place from Supabase, reads the note, revises and pays.

## Best-practice examples

### Example 1 — A production-ready runtime entry point

The agent is the same on a laptop and on Runtime; production concerns come from the
environment and a secrets vault, not hard-coding. This keeps the
[`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py) `MODEL_NAME`/env pattern and adds runtime
settings:

```python
import os

# Addresses injected by the runtime; secrets pulled from AgentCore Identity.
GATEWAY_URL = os.environ["GATEWAY_URL"]
MEMORY_ID   = os.environ["MEMORY_ID"]
APP_URL     = os.environ["APP_URL"]

def build_agent():
    # Same LangGraph agent as locally; checkpointer is external (Supabase) so a
    # new session can resume by thread_id after the microVM is recycled.
    return compile_claim_graph(checkpointer=PostgresSaver(connection()))
```

Why: identical code locally and in production, configuration from the environment, and
checkpoints **outside** the process are what make the agent resumable across sessions.

### Example 2 — Resume a paused claim in a new session with a handler's note

The "send back" path from the deck — a second session picks up the same thread:

```python
# Session 1 approved $1,180 (> $1,000), paused and ended after 60 idle seconds.
# Hours later the handler sends it back with a note; a NEW session resumes:
graph.invoke(
    Command(resume={"action": "send_back",
                    "note": "The taxi receipt is in twice"}),
    config={"configurable": {"thread_id": "CLM-1182"}},
)
# The agent revises to $940 and pays — all from the checkpoint in Supabase.
```

Why: because state is durable and keyed by thread ID, the wait between sessions can be
hours; the payment still happens exactly once, in its own node, after the human's
decision.

## UnderCover connection

- W3D4 Lab 1 moves `runtime/` and `agentcore/` from
  [`setup/setup_week3day4/`](../../../../setup/setup_week3day4) to the repo root (per
  [`AGENTS.md`](../../../../AGENTS.md)); Lab 1 ([`labs/week3day4_lab1.ipynb`](../../../../labs/week3day4_lab1.ipynb))
  deploys a hello-world agent, calls it cold then warm, and pauses/resumes across sessions.
- Brief: [`labs/week3day4_product_RUNTIME.md`](../../../../labs/week3day4_product_RUNTIME.md)
  → `docs/RUNTIME.md`. Four changes: claim approval comes back, sign off or send back, the
  agent as an AgentCore app, and the app keeps one run at a time (two sessions can run on
  Runtime). Reference: `git checkout week3day4-end`.
- `boto3` and `mangum` (Lambda adapter) are already dependencies in
  [`pyproject.toml`](../../../../pyproject.toml).

## Pitfalls & best practices

- **Do** keep checkpoints outside the process so sessions can resume by thread ID.
- **Do** source settings from the environment and secrets from a vault — never hard-code.
- **Do** restrict who may invoke the runtime to the app's IAM role.
- **Do** return immediately and poll for long-running work rather than blocking the call.
- **Remember** idle sessions end (60 s here); design for the wait.

## References

- Deck: `FDE W3D4.pptx` (extract: [`../_extracted/FDE_W3D4.txt`](../../_extracted/FDE_W3D4.txt)).
- Repo: [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py),
  [`labs/week3day4_lab1.ipynb`](../../../../labs/week3day4_lab1.ipynb),
  [`labs/week3day4_product_RUNTIME.md`](../../../../labs/week3day4_product_RUNTIME.md),
  [`setup/setup_week3day4/`](../../../../setup/setup_week3day4), [`monitor.py`](../../../../monitor.py).
