# Code patterns

Idiomatic snippets for each phase, in the stack the framework uses (OpenRouter/Groq +
LangChain `create_agent` / LangGraph, Langfuse for evals). They mirror the labs. Adapt
the names to the project: the *shape* is the reusable part, not the claim-handling
domain. Read the section for the phase you're implementing.

A note on the model: call any OpenAI-compatible provider through `ChatOpenAI` with a
`base_url`. Keep the key in the environment, never in code.

The snippets are short on purpose, so they assume a few things you define in the project:
`client` (an OpenAI-compatible client), `record_decision` (a tool that writes the
decision), `tools_for(user)` (returns the tools that user may use), `db` (a database
connection), `store` (a vector store), `checkpointer` (e.g. a Postgres or in-memory
saver), and helpers such as `is_right`, `mistake_cost` and `run_scores`.

```python
import os
from langchain_openai import ChatOpenAI

def model() -> ChatOpenAI:
    """An OpenAI-compatible model (OpenRouter, Groq, …), keyed from the environment."""
    return ChatOpenAI(
        model=os.environ["MODEL_NAME"],          # e.g. "openai/gpt-..." or a Groq model id
        base_url=os.environ["LLM_BASE_URL"],     # the provider's OpenAI-compatible endpoint
        api_key=os.environ["LLM_API_KEY"],
        timeout=120,
        max_retries=5,
    )
```

## Phase 2–3: Business logic in code, judgment in the model

Let the model judge; put deterministic rules in a tool. Never let the model do the maths.

```python
from langchain_core.tools import tool

@tool
def calculate_payout(benefit: str, covered_lines: list[float], deductible: float) -> float:
    """Apply the plan limit and the once-per-claim deductible, and return the payout."""
    gross = sum(covered_lines)
    return round(max(0.0, gross - deductible), 2)   # deterministic, testable, can't hallucinate
```

## Phase 2: Structured output (rationale before the verdict)

Constrain the decision with a schema, and put the reasoning field first so the model
reasons before it commits.

```python
from typing import Literal
from pydantic import BaseModel, Field

class Decision(BaseModel):
    rationale: str = Field(description="Why, citing the relevant rule")   # first → reason, then decide
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0, description="USD; 0 unless approved")

response = client.chat.completions.parse(model=..., messages=messages, response_format=Decision)
decision = response.choices[0].message.parsed
```

## Phase 3: The agent: tools in a loop

```python
from langchain.agents import create_agent
from langchain_core.tools import tool

@tool
def get_record(record_id: str) -> str:
    """Look something up. Tools return facts the model must not guess."""
    ...

agent = create_agent(
    model=model(),
    tools=[get_record, calculate_payout, record_decision],
    system_prompt="Decide using the rules below, then record the decision.",
)
result = agent.invoke({"messages": [{"role": "user", "content": prompt}]})
```

## Phase 3: Agentic RAG / a retrieval tool

Give retrieval its own tool so the agent decides when and what to search. Wrap an external
search so it never returns empty content (some providers reject an empty tool result).

```python
@tool
async def search_memory(query: str) -> str:
    """Search long-term memory by meaning and return what was found."""
    hits = await store.asearch(query, limit=5)
    return "\n".join(hits) or "No matching facts found."   # never empty
```

## Phase 4: Evaluate with a cost matrix and a held-out set

Score each version over the same dataset; the agent never sees the held-out answers.

```python
from langfuse import Evaluation

def score_claim(*, output, expected_output, **kwargs):          # item evaluator
    return [
        Evaluation(name="right", value=int(is_right(output, expected_output))),
        Evaluation(name="mistake_cost", value=mistake_cost(output, expected_output)),  # cost matrix
    ]

def score_run(*, item_results, **kwargs):                       # run evaluator
    s = run_scores(item_results)   # accuracy, kappa, precision/recall, straight-through, cost
    return [Evaluation(name=k, value=float(v)) for k, v in s.items()]

for _ in range(N_TIMES):          # repeat: LLMs are noisy
    result = langfuse.run_experiment(
        name="Baseline", data=items, task=task,
        evaluators=[score_claim], run_evaluators=[score_run], max_concurrency=1,
    )
```

Cohen's kappa (chance-corrected agreement; "always pick the common answer" scores 0):

```python
def kappa(p_o: float, p_e: float) -> float:
    """p_o = observed agreement (accuracy); p_e = agreement expected by chance."""
    return (p_o - p_e) / (1 - p_e)
```

## Phase 5: Durable state: a LangGraph graph with side effects in their own node

State is a typed schema with a reducer per field; nodes return partial updates (never
mutate); side effects live in their own node and are idempotent.

```python
from typing import Annotated, TypedDict
from langgraph.graph import START, END, StateGraph
from langgraph.graph.message import add_messages

class ClaimState(TypedDict):
    messages: Annotated[list, add_messages]   # reducer: append
    claim_id: str                             # default reducer: replace
    decision: str
    payout: float
    approved_by: str

def agent_node(state: ClaimState):
    return {"messages": [model().invoke(state["messages"])]}   # partial update

def pay(state: ClaimState):
    # idempotent: do nothing if already paid (check the system of record)
    db.execute("INSERT INTO payments (claim_id, amount) VALUES (%s, %s) "
               "ON CONFLICT (claim_id) DO NOTHING", (state["claim_id"], state["payout"]))

APPROVAL_LIMIT = 1000.0   # business rule in code, not in the prompt

def route(state: ClaimState) -> str:
    """After the agent decides: pay directly, ask a human first, or stop."""
    if state.get("decision") != "approve":
        return END
    return "approval" if state["payout"] > APPROVAL_LIMIT else "pay"

builder = StateGraph(ClaimState)
builder.add_node("agent", agent_node)
builder.add_node("approval", approval)   # pauses for a human
builder.add_node("pay", pay)             # side effect, its own node, after approval
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", route, ["approval", "pay", END])
builder.add_edge("approval", "pay")
builder.add_edge("pay", END)
graph = builder.compile(checkpointer=checkpointer)   # checkpoints every step
graph.invoke(claim, config, durability="sync")       # write checkpoint before next step
graph.invoke(None, config)                            # resume after a crash
```

## Phase 5: Human-in-the-loop

Pause above a threshold; resume from any process. The node re-runs on resume, so keep the
payment in its own later node.

```python
from langgraph.types import interrupt, Command

def approval(state: ClaimState):
    answer = interrupt({"payout": state["payout"]})   # waits, maybe for days
    return {"approved_by": answer["handler"]}

# later, when a human approves:
graph.invoke(Command(resume={"handler": "the approver's id"}), config)
```

## Phase 6: Security: least-privilege + layered guardrails

```python
# Authorization: scope the agent to the acting user's permissions, not the agent's own.
agent = create_agent(model=model(), tools=tools_for(user), system_prompt=...)

# Guardrail layer in the app (last line of defence), beside the model and gateway checks:
def enforce_limit(decision: Decision, limit: float) -> Decision:
    if decision.decision == "approve" and decision.payout > limit:
        decision.decision = "refer"        # over-limit never auto-approves
    return decision
```

## Phase 7: Autonomy as an explicit map in config (not in the prompt)

```python
AUTONOMY = {
    "read_record":        "auto",
    "calculate_payout":   "auto",
    "decide":             "auto",
    "pay":                "auto_if_within_limit_else_approval",
    "edit_rules":         "approval",
    "change_the_limit":   "prohibited",
    "see_held_out_evals": "prohibited",
}
```

This map is what the gateway policy and the app limit enforce: the same decision,
everywhere, auditable at a governance review.

## Phase 2–6: The architecture diagram

When the design has more than two or three components or crosses a trust boundary, draw it
in the plan as a Mermaid flowchart. One subgraph per layer, solid arrows for requests,
dashed arrows for reads and writes to state, and labels that say where each leg of the
lethal trifecta sits. Rename and remove boxes to fit the project; the layers are the
reusable part.

```mermaid
flowchart LR
  user(["User"])

  subgraph app["Application"]
    ui["Interface"]
    api["Backend API<br/>business rules and limits"]
  end

  subgraph agents["Agents"]
    check["Input check<br/>untrusted content enters here"]
    agent["Agent loop"]
  end

  subgraph gateway["Gateway"]
    policy{"Policy<br/>rule check on every call"}
  end

  subgraph knowledge["Context and memory"]
    ctx["Context layer<br/>read-only"]
    mem[("Memory<br/>per user")]
  end

  db[("System of record<br/>private data")]
  llm["Model provider<br/>data leaves here"]

  user --> ui
  ui --> api
  api --> db
  api --> check
  check --> agent
  agent -->|tool calls| policy
  policy -->|allowed calls| api
  policy --> ctx
  agent -.-> mem
  agent --> llm
```

Rules that keep it rendering in every viewer (GitHub, VS Code, mermaid-cli):

- Put each label in double quotes and keep quotes, semicolons and colons out of the label
  text itself; use `<br/>` for a line break.
- Keep node ids short and plain (`api`, `mem_c`), with no spaces or hyphens.
- Use `flowchart LR` for a layered system and `sequenceDiagram` for a step that spans
  time, such as a human approval that resumes later.
- Render it before committing (`npx @mermaid-js/mermaid-cli -i diagram.mmd -o diagram.svg`)
  and look at the result: a diagram that parses can still be unreadable.
