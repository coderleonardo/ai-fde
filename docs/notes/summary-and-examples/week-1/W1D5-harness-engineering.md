# W1D5 — Harness Engineering

> The skill of building the scaffolding around an LLM so agents take on bigger tasks
> reliably — and building UnderCover's agent harness on `create_agent`.

## Learning objectives

By the end of the day you can:

- Explain what harness engineering is.
- Describe the landscape of frameworks for building a harness.
- Apply the Claude Agent SDK and Deep Agents to a task.
- Deliver an agent harness for a business goal.

## Key concepts

### The evolution of the skill (2024 → 2026)

1. **Prompt engineering** — construct the message to the LLM.
2. **Context engineering** — construct the input to the agent.
3. **Harness engineering** — construct the scaffolding for the agent(s).

Each stage widens the scope: from the single message, to the whole input an agent sees on
a turn, to the entire system of loops, tools, state and controls around one or more
agents.

### The prompt context, piece by piece

"Context engineering" (Philipp Schmid) is assembling **the right information and tools, in
the right format, at the right time** into what the model sees on a turn. It's made of
seven pieces — knowing each one is what lets you debug *why* an agent went wrong:

| Piece | What it is | In UnderCover |
|---|---|---|
| **Instructions / system prompt** | the agent's role, rules and standing behaviour | "Decide the claim against the policy wording; refer if unsure" |
| **User prompt** | the request for this turn | "Work claim `CLM-1001`" |
| **State / history (short-term memory)** | the conversation so far, resent every turn | the tool calls and results already made on this claim |
| **Long-term memory** | facts kept across sessions, fetched with a tool | notes about a returning customer's past claims |
| **Retrieved information (RAG)** | relevant passages pulled in on demand | the sections of the policy wording that apply to this claim |
| **Available tools** | the actions the model may take, with descriptions | `read_section`, `calculate_payout`, `record_decision` |
| **Structured output** | the schema the answer must fit | the `approve / decline / refer` decision with a rationale and payout |

Two practical points: everything here **costs tokens and competes for the context window**
(so trim to what applies — the W1D4 prompt-trimming lesson), and when an agent makes a
mistake the fix is almost always a change to **one of these seven pieces** rather than a
different model.

### Defining harness engineering

> "…anytime you find an agent makes a mistake, you take the time to engineer a solution
> such that the agent never makes that mistake again." — Mitchell Hashimoto
>
> "Humans steer. Agents execute." — Ryan Lopopolo, OpenAI
>
> "Agent = Model + Harness. If you're not the model, you're the harness." — Vivek Trivedy

### What a harness includes

Where context engineering is about one turn's input, the **harness** is the whole system
around the model. It has seven pieces. With a framework, some come out of the box and the
rest you configure or build — and recognising which piece a problem belongs to is how you
decide what to change.

- **Context** — the prompts, tools and memory the model sees (the seven pieces above). In
  UnderCover: the instructions, the wording/manual lookup tools, and customer memory.
- **Workflow** — the loop the agent runs: call the model, run the tool it asks for, feed
  the result back, repeat until the goal is met. In UnderCover: read a claim → look things
  up → decide → record, one claim at a time.
- **State** — what is carried between steps so the agent can resume and not repeat work.
  In UnderCover: which claims are done, each claim's status, the running to-do list.
- **Sub-agents** — delegation to a fresh, focused agent (or a team) that reports back
  briefly. In UnderCover: a sub-agent works **one** claim in a clean context and returns a
  one-line result, keeping the main agent's context small.
- **Permissions** — sandboxes and approval gates that bound what the agent may do. In
  UnderCover: it can decide and pay up to a limit, but a payout over $1,000 waits for a
  handler, and some actions are simply off-limits.
- **Observability** — traces and evaluations so you can see and score each step (Week 2).
  In UnderCover: every model and tool call is recorded and the decisions are scored
  against the handlers' answers.
- **Self-improvement** — feeding mistakes back into the harness so they don't recur, and
  (recursively) improving how it improves (Week 2 Day 5). In UnderCover: a failed claim is
  retried, and later an improver agent proposes harness changes.

The harness goals for the UnderCover agent make these concrete: an **end goal** (every
claim ends decided), **tools** to find its own work and information, a **to-do list** it
ticks off, a **fresh context per claim**, and a **way to recover and hand back** (retry
failures, send unsure claims to a handler).

### Harness user vs harness builder

- **User of agents:** make Claude Code do more (AGENTS.md, docs, hooks, tests) — every
  build day.
- **Builder of agents:** make the UnderCover Agent do more (loop, tools, to-dos,
  sub-agents) — **the primary focus of the course**, from today on.

### Build or buy

A spectrum from most-to-build to most-bought: **direct LLM calls → `create_agent` →
Deep Agents → Claude Agent SDK**. Today you try both frameworks in labs, then extend
`create_agent` in the product.

## Best-practice examples

### Example 1 — The Claude Agent SDK harness (Lab 1)

Built-in file tools, a task list and a sub-agent with a budget cap. Straight from
[`labs/week1day5_lab1.ipynb`](../../../../labs/week1day5_lab1.ipynb):

```python
TOOLS = ["Read", "Glob", "Grep", "Write", "Task", "TaskCreate", "TaskUpdate"]

options = ClaudeAgentOptions(
    model="claude-sonnet-5-5",
    cwd=str(DESK),            # the claims desk folder
    tools=TOOLS,
    agents={"claim-handler": claim_handler},  # a fresh sub-agent per claim
    max_budget_usd=1.00,                      # a hard safety cap
)

async for message in query(prompt="Please work the queue.", options=options):
    ...
```

Why: the harness reads, searches and writes files itself; `TaskCreate/TaskUpdate` keep
the plan; `Task` gives each claim a **fresh context**; and `max_budget_usd` is the kind
of guardrail a harness engineer always adds.

### Example 2 — The Deep Agents harness (Lab 2)

The same job with a to-do middleware and a filesystem backend, from
[`labs/week1day5_lab2.ipynb`](../../../../labs/week1day5_lab2.ipynb):

```python
llm = ChatOpenAI(
    model="deepseek/deepseek-v4.1-flash",
    base_url=OPENROUTER_BASE_URL,
    reasoning_effort="low",
)

agent = create_deep_agent(
    model=llm,
    system_prompt=INSTRUCTIONS,
    subagents=[claim_handler],
    middleware=[TodoListMiddleware()],
    backend=FilesystemBackend(root_dir=DESK, virtual_mode=True),
)
```

Why: you get `ls/read_file/grep/write_file`, `write_todos` and a `task` sub-agent out of
the box — the same harness pieces as Example 1, assembled from LangChain middleware. Five
claims cost ~3 cents; the free twin runs on a free model.

### Example 3 — The same harness, hand-built on `create_agent` for the product

Day 5 upgrades the product by building the harness pieces by hand on top of
`create_agent` (the pattern in [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py)):

```python
@tool
def work_claim(claim_id: str) -> str:
    """Start a fresh agent on one claim and return a one-line result."""
    sub = create_agent(model(), tools=[list_sections, read_section, record_decision],
                        system_prompt=CLAIM_INSTRUCTIONS)
    out = sub.invoke({"messages": [{"role": "user", "content": claim_id}]})
    return out["messages"][-1].text  # one line back to the dispatcher


@tool
def list_sections(document: str) -> str:
    """List the sections of a document the agent can read."""
    ...
```

Why: a **sub-agent per claim** keeps each context small and focused; a **to-do list**
(shown on the dashboard) tracks the queue; and a **failed claim goes back** to be retried
— the "never make that mistake again" principle in code. One run works the whole queue on
DeepSeek V4.1 Flash.

## UnderCover connection

- Brief: copy [`labs/week1day5_product_HARNESS.md`](../../../../labs/week1day5_product_HARNESS.md)
  to `docs/HARNESS.md`, then "Please plan the harness" → "Please implement the plan".
- The harness goals (end goal, self-found work and information, a to-do list, a fresh
  context per claim, recovery / handoff) are spelled out under **What a harness includes**
  above; the build wires them onto `create_agent`.
- Reference build: `git checkout week1day5-end`.

## Pitfalls & best practices

- **Do** give each unit of work a fresh sub-agent context; **don't** let one context
  accumulate the whole queue.
- **Do** add guardrails (budget caps, retries, handoff to a human).
- **Do** fix mistakes in the harness, not by nagging the model each time.
- **Don't** reach for the heaviest framework if `create_agent` plus a little glue does
  the job.

## References

- Deck: `FDE W1D5.pptx` (extract: [`../_extracted/FDE_W1D5.txt`](../../_extracted/FDE_W1D5.txt)).
- Repo: [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py),
  [`labs/week1day5_lab1.ipynb`](../../../../labs/week1day5_lab1.ipynb),
  [`labs/week1day5_lab2.ipynb`](../../../../labs/week1day5_lab2.ipynb),
  [`labs/week1day5_product_HARNESS.md`](../../../../labs/week1day5_product_HARNESS.md).
