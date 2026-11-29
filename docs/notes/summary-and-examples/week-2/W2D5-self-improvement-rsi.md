# W2D5 — Self-Improvement & RSI

> An agent that improves another agent — and improves its own recipe — judged by an LLM
> against a reference answer, with a human approving each change.

## Learning objectives

By the end of the day you can:

- Explain recursive self-improvement (RSI) and how it applies to agents.
- Use an LLM as a judge with a reference answer.
- Build an agent that improves another agent at a business task.
- Add authentication with Supabase Auth.

## Key concepts

### Self-improvement loop

On W2D1 you improved the agent by hand. Today an **improver** agent runs the loop:

1. Read the results (scores and the claims it got wrong).
2. Propose a change (prompt, model or reasoning level).
3. A human approves it (seen as a diff).
4. Evaluate again on the evaluation **and held-out** sets.
5. Keep or roll back.

**Recursive:** the improver also rewrites **its own recipe** for the next round.

```mermaid
flowchart LR
  R[1. Read the results<br/>scores + wrong claims] --> P[2. Propose a change<br/>prompt / model / reasoning]
  P --> A{3. Human approves?<br/>sees the diff}
  A -->|no| P
  A -->|yes| E[4. Evaluate again<br/>eval + held-out sets]
  E --> K{5. Better, nothing worse?}
  K -->|yes| KEEP[Keep the change]
  K -->|no| ROLL[Roll it back]
  KEEP --> RE[Rewrite the recipe<br/>recursive step]
  ROLL --> RE
  RE --> R
```

The dashed-free loop is deliberate: steps 1–5 repeat each round, the **human gate** at
step 3 never goes away, and `Rewrite the recipe` is what makes it *recursive* — the
improver changes how it improves for the next pass.

### LLM as a judge, against a reference

Grade the agent's rationale against the handler's answer:

- **A** — same grounds and section, better expressed
- **B** — same grounds and same section
- **C** — partly the same, a ground or section missing
- **F** — different grounds, or contradicts the handler

A **decision model** (Jev) picks a grade instead of generating text, so it's fast
(~0.3 s) and cheap (~$0.00003) per claim.

```mermaid
flowchart LR
  AG[Agent's rationale] --> J[Jev<br/>decision model + rubric]
  REF[Handler's answer<br/>the reference] --> J
  J --> G[Grade: A / B / C / F<br/>score 3 / 2 / 1 / 0]
```

Both the agent's rationale and the handler's reference answer go in; Jev returns a single
graded score (0–3) rather than free text — that's what makes it cheap enough to run on
every claim and consistent enough to compare runs.

**More on Jev, the decision model.** Jev (TypeSafe's `typesafe/jev-1.13`, first seen on
Week 1 Day 2) is a **decision model**: instead of generating a paragraph, it chooses an
answer from a fixed set you define — here, one of the four grades. You call it with a
**`state`** (the inputs it judges — the `handler` and `agent` texts) and **`questions`**
(each a typed question; the `grade` question is a `"score"` with the rubric as its
`criteria`), and read `response.answers["grade"].score`. Why a decision model fits the
judge's job better than a chat LLM:

- **It can't ramble or go off-format** — the output is constrained to a grade, so there's
  no parsing a free-text reply and no risk of "plausible but unusable" prose.
- **Fast and cheap** — ~0.3 s and ~$0.00003 per claim, so running it over every claim in
  every run is affordable, which is what lets you compare versions.
- **Consistent** — the same inputs map to the same kind of graded answer, so the score is
  comparable from run to run (a prerequisite for the improvement loop above).

It still needs grounding to be meaningful: the **rubric** (the A/B/C/F criteria) and the
**reference answer** (the handler's reason) are what give the grade substance — without
them even a decision model just picks a plausible label. See Example 1 for the call.

### What the improver optimizes

Improve accuracy (the judge's grade), cost per claim and time per claim — **never falling
below** the business objectives: accuracy on the held-out set, a floor on the grade, and
the spend budget. Keep a change when one measure improves beyond the noise and nothing
else gets much worse. **Decide on held-out data** or you overfit to what the improver
sees.

### Why held-out data matters

The improver runs over **two** sets of claims:

- the **evaluation set** — the claims it reads, learns from, and tunes against, and
- the **held-out set** — claims kept out of sight that it never sees while proposing
  changes.

The risk is specific to a self-improving loop: the improver optimizes whatever score you
show it, so if you judge success on the **same** claims it tunes against, it will drift
toward **overfitting** — changes that lift the eval score by fitting those particular
claims (a prompt tweak that memorises an edge case) rather than genuinely deciding claims
better. The gain is an illusion that won't hold on real, unseen claims.

Held-out data is the defence:

- **Keep or roll back on the held-out score, not the eval score.** A change is only worth
  keeping if it also improves (or at least doesn't hurt) on claims the improver never saw.
- **It's a hard floor, not just a metric** — "accuracy on the held-out set" is one of the
  objectives a change may never breach (see above).
- **Never let the improver see it.** The moment held-out claims leak into what it reads or
  tunes against, they stop being held-out and the check is worthless — this is why the
  held-out answers live apart (`data/evals/`) and the agent/improver never receive them.

In short: the eval set tells the improver *what to try*; the held-out set tells **you**
*whether it actually worked*.

### Supabase Auth

Handlers sign in before they sign off or start a dispatch. Handlers added by hand with
one password; email auto-confirmed; sign-ups off. The browser gets the Supabase URL and
**publishable** key; the backend verifies sign-ins with Supabase's public key — **no
Supabase secret** in the app.

## Best-practice examples

### Example 1 — An LLM-as-judge with a rubric and reference answer

From the deck — grounding the judge with explicit criteria and the handler's answer as
reference:

```python
GRADE = {
    "type": "score",
    "instructions": "How well does `agent` match `handler`?",
    "criteria": [
        "F: different grounds", "C: partly the same",
        "B: same grounds and section", "A: same, and better expressed",
    ],
}

response = openrouter_decisions.alpha.decisions.create(
    model="typesafe/jev-1.13",
    state={"handler": handler, "agent": agent},
    questions={"grade": GRADE},
)
grade = response.answers["grade"].score   # 0 (F) to 3 (A)
```

Why: an ungrounded judge just emits plausible tokens. A rubric **plus a reference
answer** makes the score meaningful and cheap enough to run over every claim.

### Example 2 — The improver as an agent with four tools

The improver is itself a `create_agent`-style agent whose instructions are a "recipe" and
whose tools run the loop:

```python
improver = create_agent(
    model=model(),
    tools=[read_results, propose_change, run_evaluation, propose_recipe],
    system_prompt=RECIPE,   # the recipe; propose_recipe lets it rewrite this (RSI)
)
```

- `read_results` — the latest run and its mistakes
- `propose_change` — a prompt/model/reasoning change (a human approves the diff)
- `run_evaluation` — both the eval and held-out sets, via the dispatcher
- `propose_recipe` — rewrite the recipe for the next round (the recursive step)

Why: putting each step behind a tool keeps the human approval gate explicit and makes the
loop auditable — and `propose_recipe` is what turns self-improvement into *recursive*
self-improvement.

## UnderCover connection

- Lab [`labs/week2day5.ipynb`](../../../../labs/week2day5.ipynb): Jev grades each rationale,
  score version 1, run one round of improvement (propose → you approve → keep/roll back),
  then let the recipe rewrite itself for round two.
- Brief: [`labs/week2day5_product_IMPROVE.md`](../../../../labs/week2day5_product_IMPROVE.md)
  → `docs/IMPROVE.md`. The product stores configuration (prompt, rules, model, recipe) in
  **versions**, shows diffs on the dashboard for approval, and adds sign-in. Reference:
  `git checkout week2day5-end`.

## End-of-week assignments

Two challenges wrap up Week 2:

1. **Run more rounds** — keep self-improving (and recursively self-improving) to find the
   fastest, cheapest solution that stays above the objectives.
2. **Solve a problem of your own** — apply the whole week's approach to a personal or
   professional pain point: LangGraph for durable, scalable workflows, with a human in the
   loop.

## Pitfalls & best practices

- **Do** decide on held-out data to avoid overfitting to the improver's view.
- **Do** keep hard floors (held-out accuracy, a grade floor, a budget) a change may not
  breach.
- **Do** keep a human approval gate on every proposed change.
- **Don't** put a Supabase secret in the app; verify with the public key.

## References

- Deck: `FDE W2D5.pptx` (extract: [`../_extracted/FDE_W2D5.txt`](../../_extracted/FDE_W2D5.txt)).
- Repo: [`labs/week2day5.ipynb`](../../../../labs/week2day5.ipynb),
  [`labs/week2day5_product_IMPROVE.md`](../../../../labs/week2day5_product_IMPROVE.md).
