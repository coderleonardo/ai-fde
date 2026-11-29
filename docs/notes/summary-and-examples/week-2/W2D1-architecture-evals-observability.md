# W2D1 — Agent Architecture, Evals & Observability

> The common traps in agent architecture, how to measure an agent with evals, and how to
> see what it's doing with observability.

## Learning objectives

By the end of the day you can:

- Avoid the common traps with agent architecture.
- Describe evaluations and common eval metrics.
- Explain the role of observability.
- Run experiments and observe results in Langfuse.

## Key concepts

### Three traps

1. **The "Agent for X":** start with a measurable business problem; first try solving it
   *without* agents or LLMs — they aren't always needed.
2. **Human-like agents:** don't model org charts (Claims Manager → Fraud → Payout
   agents). Start with **one agent, one controlled workflow**, measure, then add agents
   only when they improve the number.
3. **Plausible vs accurate:** LLMs generate plausible content, not necessarily accurate
   content. The UnderCover Agent may write a believable rationale, so measure its
   decisions against real-world outcomes with evaluations. This is a loop you repeat, not
   a one-off check:

   ```mermaid
   flowchart LR
     A[Identify the problem] --> B[How to measure it?]
     B --> C[Build]
     C --> D[Monitor and measure]
     D --> E[Repeat]
     E --> C
   ```

   - **Identify the problem** — the measurable business problem from trap 1.
   - **How to measure it?** — pick the metric and the ground truth (handler answers, real
     outcomes) *before* you build.
   - **Build** — the agent, or a non-agent baseline first.
   - **Monitor and measure** — run the evals, trace in Langfuse, compare against the
     number.
   - **Repeat** — feed what you learn back in; each change is a new run over the same
     dataset.

### When to add another agent

Context isolation, an independent check (possibly a different LLM), cost efficiency
(cheap model for routine steps), speed (parallel lookups), or tighter permissions —
**driven by outcomes**, not aesthetics.

### Business logic belongs in code

The model makes judgment calls (is it covered? which benefit?); a **payout tool** applies
the rules (limits, the deductible once per claim, the calculation). Don't leave an LLM to
do the deductible maths.

### What to prioritise

The recommendation: **prioritise data science and system design over agent
architecture**. Start simple, add agents only for a measured reason, and don't build an
"Agent for X" for its own sake — a common architecture is useful, but stay grounded on
the problem.

| Priority | Concern | What it covers |
|---|---|---|
| 1 | **Data science** | data quality, evals, observability |
| 2 | **System design** | integrations, context layer, API and MCP gateways, governance |
| 3 | **Agent architecture** | roles and responsibilities, design patterns, agent communication |

So: get the data, evals and observability right first; then the system *around* the agent
(much of it in Week 3 — gateways and the context layer); and only then the agent
architecture itself.

### Evals

Three kinds: **direct measurement** (vs a labelled test set or real outcomes), **LLM as a
judge** (grade against criteria), **human review**. Use a *portfolio* of metrics —
model metrics plus noisier business outcomes.

### Run metrics — formulas and a worked example

Each version of the agent is scored over the same dataset. Take approval as the
**positive class** and this 2×2 confusion matrix (approve vs. not-approve) over 100
claims, comparing the agent against the handlers:

|  | Handler: approve | Handler: not-approve |
|---|---|---|
| **Agent: approve** | TP = 40 | FP = 10 |
| **Agent: not-approve** | FN = 6 | TN = 44 |

- **Accuracy** — share of decisions that match the handler.

  ```
  accuracy = (TP + TN) / N = (40 + 44) / 100 = 0.84
  ```

  *Decision accuracy* checks only the decision; *accuracy* also requires the payout to
  match.

- **Precision** — of the claims the agent approved, the share the handler also approved.

  ```
  precision = TP / (TP + FP) = 40 / (40 + 10) = 0.80
  ```

- **Recall** — of the claims the handler approved, the share the agent approved.

  ```
  recall = TP / (TP + FN) = 40 / (40 + 6) ≈ 0.87
  ```

- **Cohen's kappa** — how much the agent and the handlers agree *beyond what two
  random decisions would agree on by chance*. Plain accuracy is misleading when one
  answer dominates: if 56% of claims are "approve", an agent that blindly approves
  everything is right 56% of the time while adding no skill. Kappa corrects for that by
  subtracting the agreement you'd expect from chance alone.

  Let `p_o` be the observed agreement (the share they actually decide the same way, which
  equals accuracy) and `p_e` the agreement expected by chance. You get `p_e` from the
  **marginals** — how often each side picks each answer on its own — because if two
  parties chose independently, they'd land on the same answer at the rate
  `P(both approve) + P(both not-approve)`:

  ```
  kappa = (p_o - p_e) / (1 - p_e)

  p_o = accuracy = 0.84
  # marginals: handler approve = 46, agent approve = 50 (of 100); not-approve = 54 and 50
  p_e = (46/100 · 50/100) + (54/100 · 50/100) = 0.23 + 0.27 = 0.50
  kappa = (0.84 - 0.50) / (1 - 0.50) = 0.34 / 0.50 = 0.68
  ```

  Read the numerator as "agreement above chance" and the denominator as "the most you
  could have beaten chance by", so kappa is the **fraction of the achievable improvement
  the agent actually captured** — here 0.68, about 68% of the way from random to perfect.

  **Interpretation:** `1.0` = perfect agreement, `0` = no better than chance (the
  always-approve agent, which scores 56% accuracy but **kappa 0** on UnderCover's data),
  and negative = worse than chance. A rough reading of the positive range: ≤0.20 slight,
  0.21–0.40 fair, 0.41–0.60 moderate, 0.61–0.80 substantial, >0.80 almost perfect — so
  0.68 is "substantial". Caveat: the bands are conventions, not hard law, and kappa says
  nothing about *which* mistakes were made — that's what the cost matrix below is for.

- **Cost of mistakes** — the cost matrix summed over every claim (see below), reported in
  dollars rather than a rate.

- **Straight-through rate** — the share of claims settled without a handler.

  ```
  straight-through rate = claims_decided_without_handler / total_claims
  ```

### The cost matrix

UnderCover's is 3×3 (approve/decline/refer), because the cost of a mistake depends on
*which* mistake it is:

| Agent ↓ / Handler → | Approve | Decline | Refer |
|---|---|---|---|
| **Approve** | $0 | $1,500 | $50 |
| **Decline** | paid out | $0 | $50 |
| **Refer** | paid out | $1,500 | $0 |

A **wrongful decline costs the most** ($1,500 in complaints and lost customers); a
wrongful payment costs the amount paid out; a needless referral costs ~$50 of handler
time; a right decision costs $0 (or the difference on a wrong amount). You sum this over
every claim to get the run's **cost of mistakes** — e.g. 3 wrongful declines + 2 needless
referrals = 3·$1,500 + 2·$50 = **$4,600**.

### Observability with Langfuse

Open-source tracing/eval platform. **Traces** (every model/tool call with tokens, cost,
time), **datasets** (hard claims + handler answers), **experiments** (a version run over
a dataset), **scores**.

## Best-practice examples

### Example 1 — Move the deductible maths out of the prompt and into a tool

Trap 3 in action: let the model judge coverage, but compute the payout in code. This
matches [`labs/week2day1_payout.py`](../../../../labs/week2day1_payout.py) and the rules in
[`data/company.json`](../../../../data/company.json) (deductible once per claim).

```python
from langchain_core.tools import tool


@tool
def calculate_payout(benefit: str, covered_lines: list[float], deductible: float) -> float:
    """Apply plan limits and the once-per-claim deductible, and return the payout."""
    gross = sum(covered_lines)
    net = max(0.0, gross - deductible)   # deductible applies once per claim
    return round(net, 2)
```

Why: deterministic arithmetic is cheaper, testable and can't hallucinate a number —
exactly where "business logic belongs in code" pays off, and you prove the gain with
evals.

### Example 2 — Run an experiment in Langfuse

**The model:** a **dataset** holds test inputs with their expected outputs; an
**experiment** runs a `task` on each item and scores the result with **evaluators**; an
**item evaluator** scores one item, a **run evaluator** scores the whole run. Langfuse
keeps every run with its scores and traces, so you can compare runs side by side.

First, store the claims as a dataset once (the agent never sees `expected_output` — it's
the handler's answer, the ground truth):

```python
langfuse.create_dataset(name="harder-claims", description="Harder claims + handler decisions")
for claim in claims:
    label = labels[claim["claim_id"]]
    langfuse.create_dataset_item(
        dataset_name="harder-claims",
        id=claim["claim_id"],
        input=claim,                       # what the task receives
        expected_output={"decision": label["decision"], "payout": label["payout"]},
    )
```

The **task** runs the agent on one item; each **evaluator** returns a list of
`Evaluation(name, value)`. The item evaluator scores one claim (right? cost of the
mistake?); the run evaluator rolls the per-item results up into the run metrics above:

```python
from langfuse import Evaluation

def baseline_task(*, item, **kwargs):            # item.input is the claim
    return decide(baseline_agent, item.input)

def score_claim(*, output, expected_output, **kwargs):      # item evaluator
    return [
        Evaluation(name="right", value=int(is_right(output, expected_output))),
        Evaluation(name="mistake_cost", value=mistake_cost(output, expected_output)),
    ]

def score_run(*, item_results, **kwargs):        # run evaluator -> accuracy, kappa, ...
    scores = run_scores(score_table(item_results))
    return [Evaluation(name=k, value=float(v)) for k, v in scores.items()]
```

Then run it. Because an LLM is non-deterministic, repeat each version `N_TIMES` and keep
the per-claim tables to average and chart later:

```python
tables = []
for run in range(1, N_TIMES + 1):
    result = langfuse.run_experiment(
        name="Baseline",
        description="The agent works out each payout itself",
        data=items,                  # the dataset items
        task=baseline_task,          # runs the agent on one item
        evaluators=[score_claim],    # per-claim: right? + cost of the mistake
        run_evaluators=[score_run],  # per-run: accuracy, kappa, straight-through, ...
        max_concurrency=1,           # one claim at a time (raised to a swarm on W2D4)
    )
    print(result.format())                       # a readable summary of the run
    tables.append(score_table(result.item_results).assign(run=run))  # keep the rows
```

`result.format()` prints the run summary; `result.item_results` gives each item's
`output` and its `item` (with `id` and `expected_output`) so you can build a per-claim
table. Run a second version (`name="Payout tool"`, a different `task`) over the **same
dataset**, then in Langfuse open **Datasets → harder-claims** and select both runs to
compare them claim by claim.

Why: keeping each agent version as a run over the same dataset — with fixed evaluators and
repeated runs — is what lets you compare "baseline" vs "baseline + payout tool"
objectively instead of by vibes.

## UnderCover connection

- Lab [`labs/week2day1.ipynb`](../../../../labs/week2day1.ipynb) traces one claim in Langfuse,
  scores a run (confusion + cost matrix, precision/recall, kappa, straight-through), then
  compares the baseline vs the agent with a payout tool.
- The held-out handler answers in `data/evals/` are the ground truth the agent never
  sees.

## Pitfalls & best practices

- **Do** start from a measurable business problem and a non-agent baseline.
- **Do** agree the cost of each mistake with the business and track it beside token cost.
- **Don't** add agents to mirror human roles; add them for a measured reason.
- **Do** ground LLM-as-judge with a rubric or reference answer — it also emits plausible
  tokens.

## References

- Deck: `FDE W2D1.pptx` (extract: [`../_extracted/FDE_W2D1.txt`](../../_extracted/FDE_W2D1.txt)).
- Repo: [`labs/week2day1.ipynb`](../../../../labs/week2day1.ipynb),
  [`labs/week2day1_payout.py`](../../../../labs/week2day1_payout.py),
  [`data/company.json`](../../../../data/company.json), [`data/evals/`](../../../../data/evals).
