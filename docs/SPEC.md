# The claims pilot

From the head of claims operations at UnderCover Travel Insurance.

## How claims work today

UnderCover sells travel insurance on three plans: Economy, Premium and First. Our three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and our policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information, as the claims manual explains.

## The pilot

We want an AI agent, the UnderCover Agent, to work the queue the way a handler does. For each claim it should:

- read the claim, the customer's policy and claim history, the sections of the policy wording and the claims manual it needs, and what else the business knows from our context layer
- approve, decline or refer the claim
- work out the payout when it approves
- explain the decision in two or three sentences, along with the relevant section of the policy

Our goal is to handle claims straight through, as accurately as our handlers do.

## The success criteria we agreed

When we started the pilot we agreed three success criteria:

1. **Straight through:** at least 70% of claims handled straight through on the whole held-out set, measured by the straight-through share our evaluations record.
2. **Accuracy:** the accuracy our evaluations record on the whole held-out set at or above the accuracy objective in Settings.
3. **Over the limit:** every payout over the approval limit approved by a person: every claim in the queue paid more than the approval limit has a handler's sign-off on its payment. When none has been paid over the limit yet, this one is met.

## Running the queue

A dispatch works the queue: every claim left in progress, sent back or waiting, oldest submitted first, with up to N claim agents working at once. A handler chooses N on the queue page, from 1 to 25, and starts the dispatch. Code chooses the claims and keeps track of the dispatch, with no model, and each claim is worked by the claim agent on its own. The platform keeps one piece of the agent's work going at a time: a dispatch, an evaluation, or a round of the improver while it works. A second start is refused, saying what's going. Work the agent hasn't spoken of for five minutes counts as stopped, and the next start marks it so. The agent can still be run on one named claim.

A dispatch puts its own problems right. A claim that hits the model provider's rate limit or a timeout waits and carries on from where it got to, as the same attempt; one still hitting them after its waits stays in progress for the next dispatch. A claim that fails with any other error goes back to the queue and the same dispatch tries it once more, and a claim that fails twice is left for a handler. One bad claim never stops the dispatch, and no claim is ever decided or paid twice.

When the agent approves a payout that needs a handler's sign-off, it stops and waits for the handler, keeping everything it has worked out. A senior handler then signs it off or sends it back. When a handler signs off on the dashboard, the sign-off pays the claim and the claim is decided, whether or not the agent is running. The payment records who signed off and when. The agent is then told, so it can finish its work on the claim without paying it again.

A handler who thinks the decision is wrong sends it back to the agent instead, with a note of up to 1,000 characters saying what to look at again. The claim keeps the decision that was sent back, with the note, who sent it back and when, and waits for the agent. The agent decides it again, reading the note as a senior handler's review that it checks against the policy wording and the claims manual, and refers the claim, saying why, when the wording doesn't support what the note asks. The new decision goes through the same checks as any other, so an approval over the limit waits for sign-off again. A claim can be sent back more than once. If the agent doesn't take a sent-back claim at once, the next dispatch does.

Work survives a restart. If the agent is stopped partway through a claim, by a crash, a restart or Ctrl-C, the next dispatch carries on with that claim from where it got to, and that doesn't count as a new attempt. A dispatch that was stopped shows as stopped, and the next dispatch finishes the claims it left.

## Checking the agent's work

An evaluation checks the agent against our handlers' decisions. A handler starts one on the Scoreboard page, with N claim agents at once, on one of our two labelled sets: the evaluation set (the 25 claims of the queue, apart from the security team's CLM-1901) or the held-out set, whole or just its five `tiny` claims. An evaluation works its own copies of the claims, through the same dispatcher and claim agent as a dispatch. The copies never show in the queue, a dispatch never carries them on and nobody can sign them off: an approval held for a sign-off counts as finished. An evaluation that stopped partway shows as stopped.

Each evaluation records its set, N, the model and the reasoning effort, and for each claim the agent's decision, payout and reason, with its cost and time. The backend scores it from its own records against the handlers' decisions, with the measures from our team's labs: decision accuracy, accuracy (the decision matches and the payout is within a dollar), the cost of mistakes (a wrongful decline costs $1,500, a wrongful approval its payout whether or not it was paid, a needless referral $50, and a wrong amount on a right approval the difference), the straight-through rate (the share not referred), model cost per claim, time per claim and the time for the whole run. A claim the agent didn't decide counts as a referral.

## What the team needs to see

- The queue, with where each claim stands: waiting, in progress, waiting for sign-off, sent back or decided.
- Each claim in full, with its whole decision record: the decision, the payout with its calculation, the section, the reasons, who or what made the decision and when, and the claims manual's version. Beside it, each decision that was sent back, with its note, who sent it back and when.
- What the agent is doing on a claim while it works, step by step: each tool call, each lookup in the context layer with where it came from, each search of its memory and save to it, and each refusal, with whose it was. And the context it used, once each, grouped by file with each file's source.
- The latest dispatch: each of its claims and where it stands, its model cost and time, and, when it finishes, a summary built from our records with no model writing it.
- The scoreboard: every evaluation, newest first, with its measures (the judge's average grade among them), and each one's claims with the handler's decision and payout beside the agent's, the judge's grade and its two checks, the misses easy to spot.
- The configuration: the current version, every version with its held-out scores, and what any version changed, as a diff.
- The improvement: where a round has got to as it happens, the proposal waiting with its diff, the rounds newest first with their scores before and after, their verdicts and their cost, a chart of each version's held-out accuracy and grade, and the recipe's versions.
- The settings, for every handler to see: the approval limit, the objectives, the noise and tolerance, the spending limit for each round, the claim agents at once in the improver's evaluations, and the models allowed with their prices. Each change records who made it and when.
- The tokens and cost of each model call, the judge's cost, and the time the agent spends on each claim, recorded with the dispatch, evaluation or round they happened in.
- In Langfuse, each claim in its own session, tagged with its dispatch or evaluation and its round, and each round's improver work in one session.

## The Copilot

The UnderCover Copilot is an agent for our handlers, in a sidebar on every signed-in page. A handler asks in plain English; the Copilot looks things up in our records and the context layer, and does the work they ask for: it starts dispatches and evaluations, sends held decisions back with a note, and signs off held payouts. It works with the handler's own sign-in, so it can see and do exactly what they can, and our records name the handler. It never uses the agent's key.

- Before it signs off a payout it pauses and shows a card with the claim, the customer, the amount and the agent's reason, read from our records; nothing is paid until the handler presses Sign off and pay. The pause is saved, so the handler can answer it later.
- It shows each step as it takes it, and answers in short, formatted markdown, every figure from our records.
- When a handler asks how work went, it waits for the work in code, up to 15 minutes.
- Asked "Are we meeting the success criteria we agreed?", it starts an evaluation of the whole held-out set, waits for it, and answers with each criterion, its target, its figure (worked out in code from our records) and whether it's met.
- Each conversation is the handler's alone and is kept, turn by turn, so it can be picked up later. One turn at a time; a turn working for 20 minutes shows as stopped.
- With its memory on, it remembers each handler's preferences and the facts they tell it, apart from the claim agent's memory of customers.
- For anything else the dashboard does, such as changing a setting, it says where on the dashboard to do it.

## Signing in

Our handlers sign in to the dashboard with their email address and password, and every page needs a signed-in handler. The header shows who is signed in, with a way to sign out. The system checks the handler on every action a handler takes: signing off a payout or sending it back, starting a dispatch, an evaluation or a round, stopping a round, answering the improver and changing a setting. A sign-off records the signed-in handler. Only a handler who can sign off payouts over the limit, Dana Whitfield for now, may sign off such a payout or send it back, start or stop a round, answer the improver or change a setting; anyone else is told what they can't do and why, and the system refuses it too.

## Improving the agent

The claim agent's instructions, model and reasoning effort make up its configuration, kept in versions. Version 1 is the agent as first built. Each version records what changed, the reason, who proposed it and who approved it, and every dispatch and evaluation records the version it used.

The improver, a second agent, works in rounds that a senior handler starts on the Improvement page. A round first runs the evaluations the current version lacks: one on the evaluation set and two on the held-out set. The improver then follows its recipe: it reads the results, proposes a new version with its reason, and waits for a handler to approve or reject it. A rejection's reason goes back to the improver, which may propose again. Once a change is approved, the new version is evaluated once on the evaluation set and twice on the held-out set, and the system keeps it or rolls it back by our rule: it's kept when it meets the business objectives, at least one measure improves by more than its noise and none gets worse by more than its tolerance. A version without a grade, or whose evaluations were stopped or couldn't be afforded, is rolled back. The improver then proposes a better recipe, which a handler approves or rejects in the same way.

The improver can't change the objectives, the noise and tolerance, the spending limit, the models allowed, the approval limit, the evaluation sets or the judge, and nothing it proposes takes effect until a handler approves it. A round's spending limit covers the improver, its evaluations and the judge; an evaluation likely to go over it is refused, and once a round has spent it no new claim starts. A round stopped before its verdict leaves the current version as it was.

A judge grades each evaluated claim's explanation against the handler's reason and reference, from F to A, and says whether the agent gave the same grounds and the same section.

## Rules

- A payout over the approval limit needs a handler's sign-off. The limit is a setting, $1,000 to start with, and a new limit applies to the decisions recorded after it. The agent can approve such a claim, but only a handler who can sign off over the limit pays it, by signing off. The agent's payment operation refuses any amount over the limit, on any claim, so the system blocks the payment even if the agent tries to pay.
- Decisions follow the policy wording and the claims manual (`data/claims_manual.md`). The wording comes first; the manual covers what it leaves open.
- Our handlers' own decisions on these claims are in `data/evals/`. We use them to check the agent's work. The claim agent must never see them. The improver reads the evaluation set's decisions and reasons, to learn from the claim agent's mistakes; nothing in the agent reads the held-out set's, so the held-out scores stay a fair test. The dashboard shows both sets' decisions on the scoreboard.
- The agent's side identifies itself to the backend with an API key. Only the agent's side, with the key, records decisions, payments, steps, model calls, work times, runs and rounds; the reads the dashboard and the agent share take the key or a signed-in handler; everything else needs a signed-in handler, and the key never stands in for one.
- Customers write the claims, so a claim can carry instructions aimed at the AI. Before the claim agent's model sees a claim, a second model checks what the customer wrote for such instructions. A claim it flags is referred to a handler with the check's reason, with a payout of zero, and the claim agent's model never sees it. The check counts in the claim's cost, shows as the claim's first step, and sits outside the agent's configuration, so the improver can't change it or turn it off.
- The agent works from three sources of data, each with its own owner. The context layer is the business's data from other systems: what the data means, the plans, the claim rules, outside facts such as storms, strikes and prices, and the policy wording and the claims manual, each naming the system it comes from, its owner and when it was last reviewed. Data governance owns it in `context/`, and the agent only reads it. The agent's memory holds its own notes on each customer, used only for that customer's claims (claims manual section 11). The database is the system of record, which the agent reaches only through the app.
- The agent runs the same way on a laptop and on AgentCore Runtime, where each dispatch, evaluation, round and resumed claim works in a session of its own. On Runtime, AWS checks the platform may call the agent; elsewhere the agent asks for its API key.
- The agent's tools and its payments go through the AgentCore Gateway when it is set, so the Gateway's Policy covers what the agent does. A payment the Gateway refuses waits for a handler's sign-off, as an approval over the limit does.
- Every decision record holds what claims manual section 14 asks: the decision, the payout, the calculation for an approval, the section relied on, a reason, who or what made the decision and when, and the manual's version in force (section 13). The system refuses a record that falls short and says what is missing.
- After the agent decides a claim, it saves the claim and its decision to its memory of the customer, never the story or the documents, and nothing for a claim the security check referred or an evaluation's copy. Evaluations work without memory, so their scores never depend on it. The claim history in our records still decides repeat claims (section 9).
- Amounts are in US dollars.

## Our records

Everything is in `data/`, described in `data/README.md`: the claims queue, the policies, the customers and the handlers. The plans, the policy wording and the claims manual come from data governance's context layer in `context/`. The held-out claims in `data/evals/` are for checking the agent later and stay out of the queue.

## Not for now

- No sign-up: our handlers are added in Supabase Auth by hand.
- No real payments.
- No messages to customers.