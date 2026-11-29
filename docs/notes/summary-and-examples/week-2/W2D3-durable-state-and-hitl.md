# W2D3 — Durable State & Human in the Loop

> Agents that survive crashes and pause for a human, built on LangGraph and Supabase.

## Learning objectives

By the end of the day you can:

- Create agent workflows that are durable and production-ready.
- Build stateful agents with LangGraph and Supabase.
- Put a human in the loop for high-stakes decisions.
- Recover from crashes, keeping progress and preventing double payment.

## Key concepts

### Durable execution

A run that can stop part way and carry on from where it left off. Needed because agents
run for a long time, things fail (rate limits, timeouts, restarts), people take time to
reply, and cloud runtimes stop idle sessions.

### LangGraph

A low-level framework/runtime for long-running, stateful agents — and it's been there
since Week 1, because `create_agent` builds a LangGraph graph behind the scenes. It has
real traction (**~43M downloads/month, ~42k GitHub stars**, used by Klarna, Uber and
J.P. Morgan); similar frameworks include the OpenAI Agents SDK, Google ADK, CrewAI and
Pydantic AI.

**What's different** — why you drop down to LangGraph instead of staying on
`create_agent`:

- **Graphs you design yourself** — you lay out the nodes and edges, so the control flow
  is explicit and auditable, not hidden inside the agent loop. (Today's claim graph adds
  its own `decide`, `approval` and `pay` nodes.)
- **Durable execution** — state is checkpointed every step, so a run can stop part way
  and carry on from where it left off after a crash or restart.
- **Human in the loop** — a node can pause the graph with `interrupt()` and wait,
  possibly for days, until a person answers — then resume exactly where it stopped.
- **Streaming and memory** — stream tokens and state as the graph runs, and keep memory
  across turns through the same checkpointer.

Today uses two of these directly: **durable execution** and **human in the loop**. Three
parts make up every graph:

- **State** — what the graph keeps as it runs, saved every step. It's treated as
  **immutable**: a node never edits the state in place. Instead it **returns the fields it
  wants to change**, and LangGraph produces a new state by applying those updates (through
  the reducers below) rather than mutating the old one. That's what makes each step a
  clean, checkpointable snapshot — you can save it, resume from it or rewind to it, and two
  nodes in the same super-step can't clobber each other's writes.
- **Nodes** — functions that take the state and return what they change.
- **Edges** — which node runs next (fixed or conditional).

**Reducers** combine updates from nodes that run together in one **super-step**.

Put together, today's claim graph looks like this — nodes are the boxes, edges are the
arrows, and the whole `ClaimState` flows through and is checkpointed at each step:

```mermaid
flowchart TD
  START([START]) --> agent[agent]
  agent -->|tool call| tools[tools]
  tools --> agent
  agent -->|has a decision| decide[decide]
  decide -->|over $1,000| approval[approval<br/>interrupt → wait for a handler]
  decide -->|at or under $1,000| pay[pay]
  approval --> pay
  pay --> END([END])
```

The `approval` node is where the graph pauses for a human; `pay` is a node of its own so
resuming after approval never re-runs the payment.

### State management in depth

**1. The state is a typed schema with a reducer per field.** You declare the state's shape
once, and every node reads and writes that shape. Each field can carry a **reducer** — a
function that says *how* a node's update is combined with the value already in the state.
Two behaviours matter here:

- **Append** (e.g. the `messages` list) — a node's new messages are *added* to the list,
  so the conversation only ever grows.
- **Replace** (the default, with no reducer) — the last write wins, used for fields like
  the decision, the payout or the approver.

The reducer lives on the **field**, not in the node — so how an update merges is decided
by the state schema, consistently, wherever the write comes from.

**2. A node returns a partial update, never the whole state.** Each node is a function
that takes the current state and returns only the keys it changes. It does **not** mutate
`state` in place. LangGraph takes that partial update and merges it in through the
reducers. Because the old state is never edited, it stays intact as a snapshot — which is
exactly what lets the checkpointer keep each step on its own.

**3. A super-step applies updates through the reducers and checkpoints the result.**
LangGraph runs one round — a **super-step** (often just "step" in its code) — then merges
every node's update into the previous state using each field's reducer, and saves the new
state as a checkpoint:

```mermaid
flowchart LR
  subgraph step["one super-step"]
    X1[State X] --> N1[node 1]
    X2[State X] --> N2[node 2]
    N1 --> Y[Update Y]
    N2 --> Z[Update Z]
  end
  X0[State X] --> R{reducers<br/>combine X + Y + Z}
  Y --> R
  Z --> R
  R --> NEW[New state]
  NEW --> CP[(checkpoint)]
```

When two nodes run in the same super-step, their updates don't clobber each other:
`messages` updates are each *appended* by the append reducer, and replace-fields take the
last write. This is why reducers must be defined on the field.

**4. How the state actually evolves on one claim.** Following the graph above, each step
adds to or overwrites part of the state, and the checkpointer saves the row after each:

| After node | What changed in the state |
|---|---|
| *(start)* | `claim_id`, `messages=[the claim]` |
| `agent` | `messages` += the model's reply (a tool call or an answer) — *appended* |
| `tools` | `messages` += the tool result — *appended* |
| `agent` | `messages` += the model's next reply — *appended* |
| `decide` | `decision`, `payout`, `rationale` set — *replaced* |
| `approval` | `approved_by` set to the handler (only if over $1,000) — *replaced* |
| `pay` | no state change; it writes to the payments table (the outside world) |

The `messages` list only ever grows (a full audit trail of the conversation), while the
decision fields are overwritten as the graph firms up its answer. Every row is a
checkpoint you can resume from or rewind to. (See Example 3 for the schema and nodes in
code.)

### Checkpoints & threads

The graph's state is saved after every step to a checkpointer, keyed by a **thread_id**
(e.g. the claim ID). After a crash, `invoke(None, config)` carries on.

Each step writes a checkpoint, so the run is a chain of saved snapshots under one
thread_id. If the process dies mid-run, resuming loads the last checkpoint and continues
from there — the finished steps are not repeated:

```mermaid
flowchart LR
  A[agent] --> cpA[(checkpoint 1)]
  cpA --> B[tools] --> cpB[(checkpoint 2)]
  cpB --> C[decide] --> cpC[(checkpoint 3)]
  cpC --> X[crash / restart]
  X -.->|invoke None, same thread_id| cpC
  cpC -.->|resume from checkpoint 3| D[approval]
```

The `thread_id` is what ties the checkpoints together: pass the same one and LangGraph
knows which run to resume; pass a new one and it starts a fresh run.

### Never pay twice

After a crash the running node starts again, so make actions safe:

- an **idempotency key** on every action (the claim ID),
- **check the system of record** (has it already been paid?),
- `durability="sync"` so each checkpoint is written before the next step,
- test by killing the run part way and counting payments.

Rewinding a checkpoint does **not** undo actions in the outside world.

### Human in the loop

`interrupt()` pauses the graph until someone answers; `Command(resume=...)` continues.
The node runs again on resume, so **give side effects (like paying) their own node**.

**Designing the human's step — decide *when* to ask.** Asking is not free: over-using the
human step causes **decision fatigue**, which makes the handler rubber-stamp and defeats
the point. So ask only when the stakes justify it:

- **Ask for approval when:**
  - the payout is **above a limit** (UnderCover: over **$1,000**),
  - the agent is **unsure** (low confidence in its decision),
  - the step is **irreversible** (anything that can't be undone, like a payment).
- **Don't ask when:** the decision is routine and within the limit — let it go straight
  through. Every needless referral is handler time and fatigue for no gain.

When it does ask, the handler **sees** the decision, the amount and the reasons with the
policy section; **can** approve, reject or change the amount, with a note for the agent;
and the system **records** who decided, when, and what they were shown.

This is where durable state and the human step meet: the graph can pause at `approval`,
the process can even stop entirely, and a handler resumes it later — from the checkpoint,
not from the start:

```mermaid
sequenceDiagram
    participant G as Graph (claim run)
    participant CP as Checkpointer (Supabase)
    participant H as Handler

    G->>G: decide, payout over the $1,000 limit
    G->>CP: save state at the approval node
    G-->>H: interrupt() asks to approve the payout
    Note over G,CP: graph is paused, the process can stop or crash
    H->>G: resume with the handler's answer (maybe days later)
    G->>CP: load state from the checkpoint
    G->>G: approval runs again, then pay (its own node)
    G->>CP: save final state
```

The wait can last days and survive a restart, because the state sits in the checkpointer,
not in memory. The `approval` code re-runs on resume, which is exactly why paying lives in
a separate `pay` node — so resuming never pays twice.

### Supabase

Hosted Postgres for records and agent state. Free project, no card, pauses after a week
idle. Connect through the **session pooler** (IPv4, 15 connections). Claude Code can
inspect it read-only via the Supabase MCP server.

## Best-practice examples

### Example 1 — A durable graph with a payment node of its own

Straight from the deck: the claim graph routes to an approval node, then a separate pay
node. The $1,000 threshold is the real rule from
[`data/company.json`](../../../../data/company.json) (`payout_approval_limit`).

```python
builder = StateGraph(ClaimState)
builder.add_node("agent", agent)
builder.add_node("tools", ToolNode([calculate_payout]))
builder.add_node("decide", decide)
builder.add_node("approval", approval)   # pauses for a human
builder.add_node("pay", pay)             # side effect in its own node
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", after_agent)
builder.add_edge("tools", "agent")
builder.add_conditional_edges("decide", after_decide)  # over $1,000 -> approval
builder.add_edge("approval", "pay")
builder.add_edge("pay", END)

checkpointer = PostgresSaver(connection)         # Supabase Postgres
graph = builder.compile(checkpointer=checkpointer)
config = {"configurable": {"thread_id": "CLM-1003"}}
graph.invoke(claim, config, durability="sync")   # checkpoint before each step
graph.invoke(None, config)                        # carry on after a crash
```

Why: pay lives in its own node *after* approval, so resuming never re-runs the payment;
`durability="sync"` guarantees the checkpoint exists before the next step.

### Example 2 — Pause for a handler's sign-off

```python
def approval(state: ClaimState):
    answer = interrupt({"payout": state["payout"]})   # waits, maybe for days
    return {"approved_by": answer["handler"]}

# Later, in any process, when a handler approves on the dashboard:
graph.invoke(Command(resume={"handler": "Dana Whitfield"}), config)
```

Why: the state waits safely in the checkpointer; the handler sees the decision, amount
and reasons, and what they did is recorded (who, when, what they saw).

### Example 3 — The state schema and nodes (how state management looks in code)

The theory above, as the real `ClaimState` and two of its nodes from the lab. The
`Annotated[list, add_messages]` attaches the **append** reducer to `messages`; the other
fields have no reducer, so they **replace**.

```python
from typing import Annotated, TypedDict
from langgraph.graph.message import add_messages


class ClaimState(TypedDict):
    """What the graph keeps for one claim."""
    messages: Annotated[list, add_messages]   # reducer: append, don't replace
    claim_id: str                             # no reducer: last write wins
    decision: str
    payout: float
    rationale: str
    approved_by: str


def agent(state: ClaimState):
    """Call the model; the returned message is appended by the add_messages reducer."""
    return {"messages": [model_with_tools.invoke([system_message, *state["messages"]])]}


def decide(state: ClaimState):
    """Write three fields; each replaces its previous value (no reducer)."""
    result = decider.invoke([system_message, *state["messages"], HumanMessage("Record your decision.")])
    return {"decision": result.decision, "payout": result.payout, "rationale": result.rationale}
```

Why: each node returns a **partial update**, not the whole state, and never mutates
`state` in place — so the reducer on each field decides how the update merges, and every
step stays a clean checkpoint.

## UnderCover connection

- Lab [`labs/week2day3.ipynb`](../../../../labs/week2day3.ipynb): create Supabase, turn the
  `create_agent` we know into a hand-built graph, pause a >$1,000 claim for approval, then
  restart the kernel and resume from Supabase.
- Brief: [`labs/week2day3_product_DURABLE.md`](../../../../labs/week2day3_product_DURABLE.md)
  → `docs/DURABLE.md`. The product build makes the dashboard sign-off resume the agent and
  pay. Reference: `git checkout week2day3-end` (then `npm run seed`).

## Pitfalls & best practices

- **Do** give every side effect its own node and an idempotency key.
- **Do** use `durability="sync"` and test by killing the run.
- **Don't** assume a checkpoint rewind undoes external actions — it doesn't.
- **Don't** over-use human-in-the-loop; reserve it for limits, low confidence and
  irreversible steps.

## References

- Deck: `FDE W2D3.pptx` (extract: [`../_extracted/FDE_W2D3.txt`](../../_extracted/FDE_W2D3.txt)).
- Repo: [`labs/week2day3.ipynb`](../../../../labs/week2day3.ipynb),
  [`labs/week2day3_product_DURABLE.md`](../../../../labs/week2day3_product_DURABLE.md),
  [`data/company.json`](../../../../data/company.json), [`pyproject.toml`](../../../../pyproject.toml)
  (`langgraph-checkpoint-postgres`, `psycopg`).
