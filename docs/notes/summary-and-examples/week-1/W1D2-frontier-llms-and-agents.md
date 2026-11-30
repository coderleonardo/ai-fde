# W1D2: Frontier LLMs & Agents

> The techniques that turn a next-token predictor into a product, how to choose a model,
> and what an agent and a harness really are.

## Learning objectives

By the end of the day you can:

- Explain the techniques that turn LLMs into AI products.
- Compare models on intelligence, speed and cost.
- Define an AI agent and an agent harness.
- Build an agent with a framework like LangChain (`create_agent`).

## Key concepts

### Three layers

- Large Language Model: a statistical next-token predictor (GPT, Claude, Gemini).
- Software / inference: the code that runs the model (OpenAI Platform, Bedrock, OpenRouter).
- Product: the end-user app (ChatGPT, Claude Code).

### Six tricks that turn GPT into ChatGPT

1. Autoregression: predict the next token, append it, repeat.
2. Chat: trained on `User:/Assistant:` conversations.
3. Reasoning: training includes a thinking step before the answer.
4. Conversation history: resent each call; this is short-term "memory".
5. Context: background info that improves the answer.
6. Tools: capabilities beyond generating tokens.

The key consequence is that LLMs are stateless: "memory" is just the history sent again.

### Tokens and the context window

A token is about three quarters of a word. The context window is the maximum of input
plus output tokens. Prices are quoted per million input/output tokens, and repeated
prefixes get prompt caching. We put quality first and do not over-obsess over token cost
early.

### Choosing a model

We trade off intelligence, speed and cost. Benchmarks such as Artificial Analysis give
indicative guidance, but we make the real decision by testing on our actual business
task.

A useful way to think about how capable models are getting is the METR time horizon: the
length of a software task, measured in human hours, that a model can complete 50% of the
time. It has been growing fast, which is a reminder to re-test model choices as the
frontier moves, rather than assuming last quarter's shortlist still holds.

### Agents and harnesses: the course definition

The meaning has shifted over time:

- Sam Altman: "AI systems that can do work for you independently."
- Early-2025 consensus (Anthropic, Hugging Face, and others): AI systems where an LLM
  controls the workflow.
- Late 2025, the definition we use in the course: an LLM with tools in a loop to achieve
  a goal.

```
Agent = LLM + Tools + Loop  (to achieve a goal)
      = LLM + Harness
```

The harness is everything around the model that lets it accomplish a bigger goal. Tool
use is "largely clever prompting": the model asks for a tool, our code runs it and
returns the result, and the loop continues.

### Which framework?

This is not the most important decision: the frameworks mostly do the same things (tool
calling, the loop, structured outputs, MCP). They sit on a spectrum from lightweight
(direct calls, LangChain `create_agent`) to batteries-included (Deep Agents, Claude
Agent SDK). LangChain/LangGraph were the most common in the job postings reviewed. Behind
the scenes `create_agent` builds a LangGraph graph, which is the bridge to Week 2, where
we work with that graph directly.

## Best-practice examples

### Example 1: Structured outputs with a Pydantic schema (rationale first)

The deck shows deciding claims with a typed schema. We put the rationale before the
decision so the model reasons before it commits, and we constrain the decision with a
`Literal`. The fields mirror the UnderCover pilot in
[`docs/SPEC.md`](../../../../docs/SPEC.md) (approve/decline/refer plus payout plus
explanation).

```python
from typing import Literal
from pydantic import BaseModel, Field


class ClaimDecision(BaseModel):
    """A claim decision with the reasoning captured first."""
    rationale: str = Field(description="Why, citing the relevant policy section")
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0, description="USD; 0 unless approved")


# messages is a list of {role, content} dicts
response = client.chat.completions.parse(
    model="openai/gpt-6-luna",
    messages=messages,
    response_format=ClaimDecision,
)
decision = response.choices[0].message.parsed
```

We do this because the schema makes the output machine-usable and auditable, and putting
the rationale first measurably improves decision quality versus asking for the verdict
first.

### Example 2: An agent that looks things up and records its decision

This is the day's LangChain agent, written in the repo's `src/undercover/agent/harness.py` style:
`ChatOpenAI` on OpenRouter, two `@tool`s (one to read the policy wording, one to record
the decision), and `create_agent` running the loop.

```python
from langchain.agents import create_agent
from langchain_core.tools import tool


@tool
def get_policy_wording(section: str) -> str:
    """Return the text of one section of the policy wording."""
    return load_section(section)  # reads data/policy_wording.md


@tool
def record_decision(claim_id: str, decision: str, payout: float, rationale: str) -> str:
    """Record the agent's decision for a claim."""
    save_decision(claim_id, decision, payout, rationale)
    return "recorded"


agent = create_agent(
    model=model(),  # ChatOpenAI(base_url=OPENROUTER_BASE_URL), as in src/undercover/agent/harness.py
    tools=[get_policy_wording, record_decision],
    system_prompt="Decide the claim against the policy wording, then record it.",
)
agent.invoke({"messages": [{"role": "user", "content": "Claim CLM-1001"}]})
```

We do this because the model decides what to do and our tools do it. Reading the wording
as a tool, rather than pasting the whole document, keeps the prompt small, which is the
exact trimming Day 4 builds on.

## UnderCover connection

- Today's lab ([`labs/week1day2.ipynb`](../../../../labs/week1day2.ipynb)) decides 25 real
  claims from [`data/claims.json`](../../../../data/claims.json) and scores them against the
  handlers' answers in `data/evals/` (which the agent never sees).
- The `create_agent` plus OpenRouter pattern here is the same one in
  [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py), which Day 3 onwards builds into the product.

## Pitfalls & best practices

- Use structured outputs with a Pydantic schema, and put rationale before the verdict.
- Choose the model by testing on your task, not on leaderboards alone.
- Do not paste whole documents into the prompt when a lookup tool will do.
- Remember the model is stateless, so manage history deliberately.

## References

- Deck: `FDE W1D2.pptx` (extract: [`../_extracted/FDE_W1D2.txt`](../../_extracted/FDE_W1D2.txt)).
- Repo: [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py),
  [`labs/week1day2.ipynb`](../../../../labs/week1day2.ipynb),
  [`data/claims.json`](../../../../data/claims.json), [`docs/SPEC.md`](../../../../docs/SPEC.md).
