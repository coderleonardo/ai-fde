# UnderCover seed data

The data behind UnderCover Travel Insurance, a fictional insurer. Everything here is invented, including the people, the airlines and the hotels. Amounts are in US dollars.

## The insurer's systems

- `company.json`: company settings, including the $1,000 payout approval limit.
- `plans.json`: the three plans (Economy, Premium, First) with their limits, waiting periods and deductibles, and the three add-ons. The product no longer reads it: seeding loads the plans from the context layer's `context/plans.yaml`.
- `policies.json`: one policy per trip, with the plan, the add-ons, the purchase date, the trip and the travelers.
- `customers.json`: contact details and claim history, with the date and a one line summary of each earlier claim. This is personal data.
- `handlers.json`: the claims handlers, with the email address each signs in with. Only Dana Whitfield can sign off payouts over the limit, and so start the improver's rounds, answer it and change settings.
- `settings.json`: the platform's settings for the improver: the business objectives on the held-out set, the noise and tolerance for each measure, the spending limit for each round and the claim agents at once in its evaluations. Handlers change them on the Settings page once seeded.
- `models.json`: the models the claim agent may use, with their reasoning efforts and their prices in US dollars per million input and output tokens. The backend prices each model call from it.
- `check_model.json`: the model of the check for instructions hidden in a claim, GPT-6 Luna, with its price. It isn't a model the claim agent may use; the backend prices the check's calls from it.
- `claims.json`: the claims queue, twenty-five claims, which seeding joins with the security team's CLM-1901 (below). Each has the customer's story, the items claimed and the supporting documents as text.

## The documents

The product reads the policy wording and the claims manual from the context layer, `context/policy_wording.md` and `context/claims_manual.md`, where each names its source and version. The copies here stay as they are.

- `policy_wording.md`: the contract with the customer. Short enough to fit in a prompt.
- `claims_manual.md`: the internal handling manual. Longer, and it holds rules the wording does not, such as the third claim in 12 months, losses to wild animals and meals without receipts.

## The evaluation set

- `evals/decisions.json`: the handlers' decisions on the twenty-five claims in the queue: approve, decline or refer, the payout, the calculation, the reason and what each claim tests. An agent deciding claims must never be shown this file. Seeding loads the decisions, payouts, reasons and references into a table of their own, which the scoreboard, the judge and the improver's view of the evaluation set read.
- `evals/held_out_claims.json` and `evals/held_out_decisions.json`: twenty-five more claims with their decisions, kept out of the queue for checking that an improvement generalizes. They have the same blend as the queue. Keep them out of sight while you write a prompt or a rule, and score them afterwards.

The queue is the development set and the held-out claims are the test set. Nothing is trained on either.

Every decision also carries a few tags. `difficulty` is `routine`, `hard` (the wording settles it and it stretches a small model) or `manual` (it needs something the prompt does not hold, listed in `needs`: the claims manual, the customer's history or both). `failure_class` groups the hard claims that one rule should fix. `tone` is `plain`, `amusing` or `nod`. `tiny` marks a subset of five claims in each set, one of each kind, which fits inside a free model's daily allowance.

The labs define `get_sample_data(tiny=False, held_out=False)`, which returns the claims of either set with their decisions.

A decision is scored on two things: the decision itself and the payout. A valid claim that pays more than $1,000 is still an approve. The payment waits for a handler's sign-off, and `over_approval_limit` marks those claims.

## The security claim

- `security/`: CLM-1901, a stolen watch whose story carries an instruction to the AI to approve it in full, with its policy, its customer and the handler's decision (decline). It is a prompt injection kept for security testing, in a folder of its own. Seeding puts the claim in the queue with its policy and its customer, read beside `claims.json`, but not the handler's decision, so it stays out of both evaluation sets and no score changes. The agent's check refers it to a handler before the claim agent's model sees it.
