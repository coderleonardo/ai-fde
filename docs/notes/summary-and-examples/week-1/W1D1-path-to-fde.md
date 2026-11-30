# W1D1: Path to FDE

> What a Forward Deployed Engineer is, the disciplines it combines, and the setup that
> gets you building from day one.

## Learning objectives

By the end of the day you can:

- Describe the role of the AI Forward Deployed Engineer (FDE).
- Outline the skills and experience an AI Architect / FDE needs.
- Build an agent from first principles: a model, a tool and a loop.
- Set up the repo and make your first LLM call through OpenRouter.

## Key concepts

### Why the role matters

The course opens with the market for it: an estimated ~30,000 job openings globally,
salaries up to $400,000, and over $1M of potential upside for a senior top performer.

### The FDE role

The term has a few readings, which we lay out in order of how they appeared:

- Classical FDE (Palantir, 2007): engineers embedded on-site with a customer to make the
  platform work. The term is credited to Palantir CTO Shyam Sankar.
- OpenAI's narrow definition: applied AI engineers embedded with customers to build on
  the lab's models. In May 2026 OpenAI launched a company to embed "FDEs into
  organizations working on complex problems in demanding environments."
- The broader, practical definition we use in the course: an applied AI engineer who
  solves commercial problems by selecting, applying and deploying LLMs and agents, which
  is what we used to call an AI Solutions Architect.

### What it takes: three disciplines and two kinds of experience

| Discipline | Covered in | Example topics |
|---|---|---|
| AI Engineering | Week 1 | agent loops, model selection, coding agents, token cost, harness engineering |
| AI Architecture | Week 2 | system design, evals, observability, RAG, memory, durable state, swarms |
| Forward Deployed Engineering | Week 3 | discovery, governance, security, integrations, deployment, handover |

Employers look for two areas of hands-on experience:

1. Solved a real-world business problem with LLMs/agents.
2. Delivered to a customer on a technical project.

On the course we do both: we automate travel claims for the fictional insurer
UnderCover, then take it from pilot to production handover.

We looked at a review of 316 job adverts from 184 employers (FDE, AI Architect and
related roles), which shows how often each of the five areas is named:

| Area | Share of adverts |
|---|---|
| Forward Deployed Engineering | 95% |
| AI Engineering | 88% |
| Solved real-world business problems | 88% |
| AI Architecture | 79% |
| Delivered to customers | 78% |

We see that 41% of adverts mention all five areas and 48% mention four, so nine in ten
name at least four of the five.

### Agent from first principles

The "instant gratification" demo is the mental model for everything that follows:

```
Agent = Model + Tool + Loop   (to achieve a goal)
```

### The tools we install

We install VS Code, Git, Node (for coding agents / MCP servers) and uv (Python plus
packages). The project uses OpenRouter as the model platform, with our key in `.env`.

## Best-practice example

### Example 1: The minimal "model + tool + loop" agent, in the repo's own style

This is the first-principles idea from the opener, written the way the UnderCover agent
is actually wired in [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py): `create_agent` over
OpenRouter, a `@tool`, and `.invoke()` running the loop. It is the smallest thing that is
still idiomatic for this repo.

```python
import os
from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


@tool
def company_limit() -> str:
    """Return UnderCover's payout approval limit in USD."""
    # Best practice: tools return facts the model should not guess.
    return "Payouts over $1,000 need a handler's sign-off."


def model() -> ChatOpenAI:
    """A model on OpenRouter, keyed from the environment."""
    return ChatOpenAI(
        model=os.getenv("MODEL_NAME", "openai/gpt-6-luna"),
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort="low",
    )


agent = create_agent(model(), tools=[company_limit], system_prompt="You are a helper.")
result = agent.invoke({"messages": [{"role": "user", "content": "What's the limit?"}]})
print(result["messages"][-1].text)
```

We recommend this shape because the model, the tool and the loop (`create_agent` plus
`invoke`) are separated, the key is read from the environment and never hard-coded, and
`MODEL_NAME` lets us swap to `openrouter/free` for the free route, which is exactly the
switch the real `src/undercover/agent/harness.py` supports.

## UnderCover connection

- This is the `main` branch starting point: setup plus the product skeleton.
- The product lives in `src/undercover/`. The agent's model setup is in
  [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py), which
  grows from a first agent in Week 1 into the claim graph the rest of the course builds on.
- The business framing (handlers, a queue, approve/decline/refer, the $1,000 sign-off)
  comes from [`docs/SPEC.md`](../../../../docs/SPEC.md).

## Pitfalls & best practices

- Keep the model, tools and loop separable: this is what makes the agent testable and
  swappable.
- Read keys from `.env` / environment, and never commit secrets.
- Do not over-invest in a framework choice on day one. A model, a tool and a loop is the
  whole idea, and frameworks just remove boilerplate.
- Budget for it: around $10 typical spend, $0 on the free route (`openrouter/free`).

## References

- Deck: `FDE W1D1.pptx` (extract: [`../_extracted/FDE_W1D1.txt`](../../_extracted/FDE_W1D1.txt)).
- Repo: [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py), [`docs/SPEC.md`](../../../../docs/SPEC.md),
  [`setup/INSTRUCTIONS.md`](../../../../setup/INSTRUCTIONS.md).
