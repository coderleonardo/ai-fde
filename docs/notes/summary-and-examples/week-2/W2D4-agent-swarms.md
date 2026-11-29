# W2D4 — Agent Swarms

> Running many agents in parallel with a LangGraph dispatcher, and handling the limits
> that appear at scale.

## Learning objectives

By the end of the day you can:

- Distinguish agent **teams, swarms and fleets**.
- Run a swarm of agents confidently with LangGraph.
- Handle rate limits, connection caps and retries at scale.
- Measure quality, cost and speed on an eval scoreboard.

## Key concepts

### Teams, swarms and fleets

- **Team:** a few agents coordinated on one task (e.g. Claude Code agent teams — a lead
  and teammates share a task list).

  ```mermaid
  flowchart LR
    L[Lead] --> T1[agent]
    L --> T2[agent]
    L --> T3[agent]
  ```

- **Swarm:** many agents working in parallel (up to tens/hundreds at once).

  ```mermaid
  flowchart LR
    D[Dispatcher] --> S1[agent]
    D --> S2[agent]
    D --> S3[agent]
    D --> S4[...]
  ```

- **Fleet:** every agent a business runs and governs, managed in one place.

  ```mermaid
  flowchart LR
    G[Governance] --> F1[Team]
    G --> F2[Swarm]
    G --> F3[single agent]
  ```

Immediate goal: **speed**. More interesting goal: **complexity of task**.

**A2A vs a tool call:** the Agent-to-Agent protocol is for agents built by *different*
teams on *different* infrastructure to talk to each other. For your own agents calling
your own agents — like the dispatcher calling claim agents — a plain tool call (or a
`Send`) is simpler and is what we use here.

### A LangGraph graph with no LLM

The **dispatcher** is business logic in code — a LangGraph graph that fans out one
`Send` per claim and caps concurrency. No LLM in the dispatcher itself; each `work_claim`
runs the claim agent.

### Limits, caps and retries at scale (N=25 agents)

| Problem | Control |
|---|---|
| Rate limits (429) | `RetryPolicy` with backoff |
| Supabase free pooler allows 15 connections | `max_concurrency` cap |
| A timed-out call may have already paid | the claim-ID idempotency key; backend refuses to pay twice |

More agents finish sooner, **but the slowest item sets the clock** and shared resources
limit the gain.

## Best-practice examples

### Example 1 — The dispatcher: fan out, cap, and combine results

From the deck. Note `operator.add` as the **reducer** that gathers each agent's result,
and `max_concurrency` as the safety cap:

```python
import operator
from typing import Annotated, TypedDict
from langgraph.graph import START, END, StateGraph
from langgraph.types import Send


class Dispatch(TypedDict):
    claims: list[str]
    results: Annotated[list, operator.add]   # reducer merges parallel results


def fan_out(state: Dispatch):
    return [Send("work_claim", claim_id) for claim_id in state["claims"]]


builder = StateGraph(Dispatch)
builder.add_node("list_claims", list_claims)
builder.add_node("work_claim", work_claim)       # runs one claim agent
builder.add_edge(START, "list_claims")
builder.add_conditional_edges("list_claims", fan_out, ["work_claim"])
builder.add_edge("work_claim", END)
dispatcher = builder.compile()

dispatcher.invoke({}, {"max_concurrency": 5})    # cap to respect the 15-connection pooler
```

Why: the dispatcher is deterministic orchestration — it belongs in code, like the payout
tool. `max_concurrency` keeps you under Supabase's connection limit, and the reducer
makes parallel results safe to combine.

### Example 2 — Safe retries at scale

```python
from langgraph.pregel import RetryPolicy

builder.add_node(
    "work_claim", work_claim,
    retry=RetryPolicy(max_attempts=3, backoff_factor=2.0),  # handle 429s
)
```

Why: retries recover from transient rate limits, and because every payment carries the
claim-ID idempotency key, a retried-after-timeout claim can't pay twice.

## UnderCover connection

- Lab [`labs/week2day4.ipynb`](../../../../labs/week2day4.ipynb): a dispatcher with a
  stand-in (no LLM), then a real swarm of payout agents on the harder claims, scored as
  one Langfuse run, comparing time and cost at N=5 vs N=25.
- Brief: [`labs/week2day4_product_SWARM.md`](../../../../labs/week2day4_product_SWARM.md) →
  `docs/SWARM.md`. The product build starts a dispatch from the dashboard and adds an eval
  scoreboard (accuracy, cost, time per run). Reference: `git checkout week2day4-end`.

## Pitfalls & best practices

- **Do** cap concurrency to the tightest shared resource (here, 15 DB connections).
- **Do** use `RetryPolicy` for 429s and keep payments idempotent.
- **Don't** expect linear speed-up — the slowest claim bounds the run.
- **Do** keep the dispatcher LLM-free; it's orchestration, not reasoning.

## References

- Deck: `FDE W2D4.pptx` (extract: [`../_extracted/FDE_W2D4.txt`](../../_extracted/FDE_W2D4.txt)).
- Repo: [`labs/week2day4.ipynb`](../../../../labs/week2day4.ipynb),
  [`labs/week2day4_product_SWARM.md`](../../../../labs/week2day4_product_SWARM.md).
