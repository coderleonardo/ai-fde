"""What the agent's work costs: the tokens and cost of each model call, and its time."""

from datetime import datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import ColumnElement, Connection, func, insert, select

from backend.auth import AGENT
from backend.claims import load_claim
from backend.db import Db, now
from backend.models import Totals, UsageIn, WorkIn
from backend.settings import price
from backend.tables import usage, work_times

router = APIRouter()


@router.post(
    "/api/claims/{claim_id}/usage", operation_id="record_usage", dependencies=[AGENT]
)
def record_usage(claim_id: str, usage_in: UsageIn, db: Db) -> Totals:
    """Record one model call's tokens on a claim, priced, with its run or none."""
    load_claim(db, claim_id)
    cost = price(db, usage_in.model, usage_in.input_tokens, usage_in.output_tokens)
    db.execute(
        insert(usage).values(
            claim_id=claim_id, at=now(), cost=cost, **usage_in.model_dump()
        )
    )
    db.commit()
    return claim_totals(db, claim_id)


@router.post(
    "/api/claims/{claim_id}/work", operation_id="record_work", dependencies=[AGENT]
)
def record_work(claim_id: str, work: WorkIn, db: Db) -> Totals:
    """Record a spell of the agent's work on a claim, with its run or none."""
    load_claim(db, claim_id)
    db.execute(insert(work_times).values(claim_id=claim_id, **work.model_dump()))
    db.commit()
    return claim_totals(db, claim_id)


def totals(
    db: Connection, used: ColumnElement[bool], worked: ColumnElement[bool]
) -> Totals:
    """The cost, tokens and time of the model calls and the work that match.

    Wall time runs from the first spell's start to the last one's end.
    """
    calls = db.execute(
        select(usage.c.cost, usage.c.input_tokens, usage.c.output_tokens).where(used)
    ).all()
    spells = db.execute(
        select(work_times.c.started_at, work_times.c.seconds).where(worked)
    ).all()
    starts = [datetime.fromisoformat(s.started_at) for s in spells]
    ends = [
        start + timedelta(seconds=s.seconds)
        for start, s in zip(starts, spells, strict=True)
    ]
    return Totals(
        cost=sum(c.cost for c in calls),
        input_tokens=sum(c.input_tokens for c in calls),
        output_tokens=sum(c.output_tokens for c in calls),
        agent_seconds=sum(s.seconds for s in spells),
        wall_seconds=(max(ends) - min(starts)).total_seconds() if spells else 0,
    )


def run_totals(db: Connection, run_id: str) -> Totals:
    """Everything a run's claims used, failed attempts included."""
    return totals(db, usage.c.run_id == run_id, work_times.c.run_id == run_id)


def claim_totals(db: Connection, claim_id: str) -> Totals:
    """Everything one claim used, in any run or none."""
    return totals(db, usage.c.claim_id == claim_id, work_times.c.claim_id == claim_id)


def by_claim(db: Connection, run_id: str) -> dict[str, tuple[float, float]]:
    """The cost and agent time of each claim a run worked, in two queries."""
    costs = {
        row.claim_id: row.cost
        for row in db.execute(
            select(usage.c.claim_id, func.sum(usage.c.cost).label("cost"))
            .where(usage.c.run_id == run_id)
            .group_by(usage.c.claim_id)
        )
    }
    times = {
        row.claim_id: row.seconds
        for row in db.execute(
            select(
                work_times.c.claim_id, func.sum(work_times.c.seconds).label("seconds")
            )
            .where(work_times.c.run_id == run_id)
            .group_by(work_times.c.claim_id)
        )
    }
    return {
        claim_id: (costs.get(claim_id, 0.0), times.get(claim_id, 0.0))
        for claim_id in {*costs, *times}
    }
