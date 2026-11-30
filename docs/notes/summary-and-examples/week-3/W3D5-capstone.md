# W3D5 — Capstone: The UnderCover Copilot

> The final build — a copilot for claims handlers — the handover conversation, your own
> assignment, and the teardown.

## Learning objectives

By the end of the day you can:

- Confidently build agents with durable state, memory and runtimes.
- Hand over an agent solution with evidence against evals / success criteria.
- Lay out the next steps to deliver impact as an AI Architect and FDE.
- Call yourself an AI Engineer, an AI Architect and an AI FDE.

## Key concepts

### The UnderCover Copilot

A copilot agent for claims handlers, bringing together everything from the course:

- **Durable state** — LangGraph checkpoints in Supabase; pick up any conversation later;
  asks the handler before paying.
- **Production runtime** — AgentCore Runtime, a session per conversation, keeps working
  after the reply.
- **Namespaced memory** — AgentCore Memory, a namespace per handler, remembers each
  handler's preferences.
- A LangGraph agent loop with the **claim agent's tools** and the **handler's login** — it
  can do only what the handler can do.

### The Copilot sidebar

The handler asks a question; tool calls appear as cards as they happen
(`get_claim`, `list_steps`, `lookup_term`), then the full answer. Signed in as the
handler, scoped to the handler's permissions.

### The handover conversation

Five questions for the deployed Copilot:

1. "Work the queue with 10 agents and tell me what needs me" — a dispatch on Runtime.
2. "Why does CLM-1011 need me?" — its steps, the wording and the payout limit.
3. "Send it back with a note" — the claim agent picks it up in a new session.
4. "Sign off on another one" — the Copilot asks before it pays.
5. "Are we meeting the success criteria we agreed?" — an evaluation on held-out claims.

**Success criteria agreed at discovery:** a straight-through share handled with no
handler; accuracy at least as good as the handlers; every over-limit payout approved by a
person. (Agree them at the start, measure them at handover.)

### Where you stand — the job market

The same five areas that framed Day 1 are how employers hire. From a review of **316
adverts across 184 employers** (FDE, AI Architect and related roles), the share naming
each area:

| Area | Share | Covered in |
|---|---|---|
| Forward Deployed Engineering | 95% | Week 3 |
| AI Engineering | 88% | Week 1 |
| Solved real-world business problems | 88% | your assignment |
| AI Architecture | 79% | Week 2 |
| Delivered to customers | 78% | with a real user |

The last two are the "next steps" the course points you to: your own deployed assignment,
then solving a problem for a real user.

### Your assignment

Build your own LangGraph solution on AgentCore Runtime for a business problem where agents
**make decisions within limits**: decisions with limits (a person signs off above the
limit), durable state, an enterprise context layer, long-term memory (namespace per user),
runtime deployment. **Start by defining evals and end by measuring them.**

### Teardown

Delete both runtimes, the Gateway and its Policy, credential providers, both Memories, the
Lambda app and context layer (with roles and logs), and the account setup (CLI key, CDK
bootstrap). Check three ways: UnderCover's resources by name, everything on the account via
AWS Resource Explorer, and the cost (today and last 30 days).

## Best-practice example

### Example — The Copilot as a LangGraph agent scoped to the handler's login

The Copilot reuses the claim agent's tools but runs **as the signed-in handler**, so its
authority never exceeds theirs — the "what the agent may see and do" principle from
[W3D3](W3D3-context-layer-and-integrations.md), applied to a chat agent. It builds on the
`create_agent`/LangGraph pattern from [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py):

```python
def build_copilot(handler_id: str):
    """A copilot that can do only what this handler can do."""
    return compile_copilot_graph(
        tools=[get_claim, list_steps, lookup_term, sign_off, send_back],
        # Memory namespaced per handler — remembers their preferences
        memory_namespace=f"/actor/{handler_id}/preferences/",
        # Durable: a conversation can be resumed later by thread_id
        checkpointer=PostgresSaver(connection()),
        # Authorization: the handler's own permissions, not the agent's
        principal=handler_id,
    )

# Asks before paying — a human-in-the-loop step, as on W2D3
def sign_off(state):
    answer = interrupt({"claim": state["claim_id"], "payout": state["payout"]})
    return {"approved_by": answer["handler"]}
```

Why: scoping the Copilot to the handler's login enforces authorization at the agent level;
namespaced memory keeps each handler's preferences separate; and `interrupt()` keeps a
human in the loop before any payment — the capstone of durable state + memory + HITL +
runtime.

## UnderCover connection

- Brief: [`labs/week3day5_product_COPILOT.md`](../../../../labs/week3day5_product_COPILOT.md)
  → `docs/COPILOT.md`. Reference: `git checkout week3day5-end` (the finished product).
- Lab 1 ([`labs/week3day5_lab1.ipynb`](../../../../labs/week3day5_lab1.ipynb)) deploys all of
  UnderCover to AWS (app + Gateway + Policy + context layer + both Memories + both
  runtimes) and runs the handover conversation; Lab 2
  ([`labs/week3day5_lab2.ipynb`](../../../../labs/week3day5_lab2.ipynb)) is the final
  teardown.

## Pitfalls & best practices

- **Do** scope the Copilot to the signed-in handler's permissions.
- **Do** keep an approval step before any payment.
- **Do** hand over with evidence: measure the agreed success criteria on held-out data.
- **Do** run the teardown and verify with Resource Explorer and the cost report —
  AWS has no hard spending cap.
- **Next:** build real projects, solve a problem for a real user, and show the work
  (public repo, demo, write-up).

## References

- Deck: `FDE W3D5.pptx` (extract: [`../_extracted/FDE_W3D5.txt`](../../_extracted/FDE_W3D5.txt)).
- Repo: [`labs/week3day5_product_COPILOT.md`](../../../../labs/week3day5_product_COPILOT.md),
  [`labs/week3day5_lab1.ipynb`](../../../../labs/week3day5_lab1.ipynb),
  [`labs/week3day5_lab2.ipynb`](../../../../labs/week3day5_lab2.ipynb),
  [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py).
