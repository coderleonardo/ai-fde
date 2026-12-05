"""The measures from our team's labs: the agent's answers against the handlers'."""

from dataclasses import dataclass
from typing import TypedDict

from backend.models import Decision

WRONGFUL_DECLINE = 1500.0
NEEDLESS_REFERRAL = 50.0
PAYOUT_TOLERANCE = 1.0


@dataclass(frozen=True)
class Answer:
    """A decision on a claim and its payout."""

    decision: Decision
    payout: float


def agent_answer(decision: Decision | None, payout: float | None) -> Answer:
    """The agent's answer. A claim it didn't decide counts as a referral."""
    if decision is None:
        return Answer("refer", 0.0)
    return Answer(decision, payout or 0.0)


def is_right(agent: Answer, handler: Answer) -> bool:
    """The decision matches the handler's and the payout is within a dollar."""
    return (
        agent.decision == handler.decision
        and abs(agent.payout - handler.payout) <= PAYOUT_TOLERANCE
    )


def mistake_cost(agent: Answer, handler: Answer) -> float:
    """What the agent's answer costs UnderCover, against the handler's decision.

    A wrongful decline costs $1,500, a wrongful approval its payout whether or not
    it was paid, a needless referral $50, and a wrong amount on a right approval
    the difference.
    """
    if agent.decision == handler.decision:
        if agent.decision == "approve":
            return abs(agent.payout - handler.payout)
        return 0.0
    if agent.decision == "decline":
        return WRONGFUL_DECLINE
    if agent.decision == "approve":
        return agent.payout
    return NEEDLESS_REFERRAL


@dataclass(frozen=True)
class Scored:
    """One claim of an evaluation: both answers, and what the agent's used."""

    agent: Answer
    handler: Answer
    cost: float
    seconds: float
    grade: float | None


def average_grade(rows: list[Scored]) -> float | None:
    """The judge's average grade over the claims it graded; none if none were."""
    graded = [r.grade for r in rows if r.grade is not None]
    return sum(graded) / len(graded) if graded else None


class Scores(TypedDict):
    decision_accuracy: float
    accuracy: float
    grade: float | None
    cost_of_mistakes: float
    straight_through: float
    cost_per_claim: float
    seconds_per_claim: float
    run_seconds: float


def measures(rows: list[Scored], run_seconds: float) -> Scores:
    """An evaluation's measures over its claims: quality, cost and time."""
    n = len(rows) or 1
    return Scores(
        decision_accuracy=sum(r.agent.decision == r.handler.decision for r in rows) / n,
        accuracy=sum(is_right(r.agent, r.handler) for r in rows) / n,
        grade=average_grade(rows),
        cost_of_mistakes=sum(mistake_cost(r.agent, r.handler) for r in rows),
        straight_through=sum(r.agent.decision != "refer" for r in rows) / n,
        cost_per_claim=sum(r.cost for r in rows) / n,
        seconds_per_claim=sum(r.seconds for r in rows) / n,
        run_seconds=run_seconds,
    )
