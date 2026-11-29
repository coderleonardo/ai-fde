"""Evaluations: copies of a labelled set worked by the agent, scored on the scoreboard.

This module and seeding are the only ones that read the handlers' decisions.
"""

import json

from fastapi import APIRouter, HTTPException
from sqlalchemy import Connection, insert, select

from backend import agent_service
from backend.auth import AGENT, SIGNED_IN
from backend.db import Db
from backend.models import (
    EvalSet,
    Evaluation,
    EvaluationClaim,
    EvaluationIn,
    EvaluationSummary,
    Measures,
    Run,
    StartEvaluationIn,
)
from backend.runs import add_claim, handing_to_the_agent, load_run, new_run
from backend.scoring import (
    Answer,
    Scored,
    agent_answer,
    is_right,
    measures,
    mistake_cost,
)
from backend.seed import claim_row
from backend.tables import claims, grades, handler_decisions, held_out_claims, runs
from backend.usage import by_claim

router = APIRouter()

YES = 0.5  # a check the judge gives this probability or more shows as yes

# The columns a copy takes from the claim it copies: the claim as it was submitted.
SUBMITTED = (
    "policy_id",
    "customer_id",
    "claim_type",
    "submitted_on",
    "incident_date",
    "incident_location",
    "summary",
    "story",
    "items",
    "amount_claimed",
    "documents",
)


def set_claims(db: Connection, eval_set: EvalSet, tiny: bool) -> list[str]:
    """The ids of a labelled set's claims, or of its five tiny ones."""
    query = select(handler_decisions.c.claim_id).where(
        handler_decisions.c.eval_set == eval_set
    )
    if tiny:
        query = query.where(handler_decisions.c.tiny)
    return list(db.scalars(query.order_by(handler_decisions.c.claim_id)))


def submitted(db: Connection, eval_set: EvalSet, claim_id: str) -> dict:
    """A set's claim as it was submitted: from the queue, or from the held-out set."""
    if eval_set == "held_out":
        data = db.execute(
            select(held_out_claims.c.data).where(held_out_claims.c.claim_id == claim_id)
        ).scalar_one()
        return {k: v for k, v in claim_row(json.loads(data)).items() if k in SUBMITTED}
    row = db.execute(select(claims).where(claims.c.claim_id == claim_id)).one()
    return {column: getattr(row, column) for column in SUBMITTED}


def copy_claims(db: Connection, run_id: str, eval_set: EvalSet, tiny: bool) -> None:
    """Copy a set's claims for an evaluation, each waiting, with a new id."""
    for claim_id in set_claims(db, eval_set, tiny):
        copy_id = f"{claim_id}-{run_id.removeprefix('RUN-')}"
        db.execute(
            insert(claims).values(
                **submitted(db, eval_set, claim_id),
                claim_id=copy_id,
                status="waiting",
                failures=0,
                evaluation_id=run_id,
            )
        )
        add_claim(db, run_id, copy_id, claim_id)


@router.post(
    "/api/evaluations",
    operation_id="start_evaluation",
    status_code=202,
    dependencies=[SIGNED_IN],
)
def start_evaluation(start: StartEvaluationIn) -> StartEvaluationIn:
    """Ask the agent's service to start an evaluation of a labelled set."""
    with handing_to_the_agent():
        agent_service.start_evaluation(start.concurrency, start.eval_set, start.tiny)
    return start


def new_evaluation(
    db: Connection, evaluation: EvaluationIn, round_id: str | None
) -> str:
    """Record an evaluation with its copies, uncommitted, and return its id."""
    run_id = new_run(db, "evaluation", evaluation, round_id)
    copy_claims(db, run_id, evaluation.eval_set, evaluation.tiny)
    return run_id


@router.post(
    "/api/runs/evaluations", operation_id="create_evaluation", dependencies=[AGENT]
)
def create_evaluation(evaluation: EvaluationIn, db: Db) -> Run:
    """Record an evaluation that the agent's service is starting, with its copies."""
    run_id = new_evaluation(db, evaluation, None)
    db.commit()
    return load_run(db, run_id)


def score(db: Connection, run: Run) -> Evaluation:
    """Score an evaluation from its own records against the handlers' decisions."""
    handler = {
        row.claim_id: Answer(row.decision, row.payout)
        for row in db.execute(
            select(handler_decisions).where(
                handler_decisions.c.eval_set == run.eval_set
            )
        )
    }
    reasons = {
        row.claim_id: row.reasons
        for row in db.execute(
            select(claims.c.claim_id, claims.c.reasons).where(
                claims.c.evaluation_id == run.run_id
            )
        )
    }
    used = by_claim(db, run.run_id)
    graded = {
        row.claim_id: row
        for row in db.execute(select(grades).where(grades.c.run_id == run.run_id))
    }
    rows: list[EvaluationClaim] = []
    scored: list[Scored] = []
    for copy in run.claims:
        agent = agent_answer(copy.decision, copy.payout)
        expected = handler[copy.source_claim_id]
        cost, seconds = used.get(copy.claim_id, (0.0, 0.0))
        judged = graded.get(copy.claim_id)
        scored.append(
            Scored(agent, expected, cost, seconds, judged.score if judged else None)
        )
        rows.append(
            EvaluationClaim(
                claim_id=copy.claim_id,
                source_claim_id=copy.source_claim_id,
                status=copy.status,
                handler_decision=expected.decision,
                handler_payout=expected.payout,
                agent_decision=copy.decision,
                agent_payout=copy.payout,
                reasons=reasons[copy.claim_id],
                right=is_right(agent, expected),
                mistake_cost=mistake_cost(agent, expected),
                cost=cost,
                seconds=seconds,
                grade=judged.score if judged else None,
                letter=judged.letter if judged else None,
                same_grounds=judged.same_grounds >= YES if judged else None,
                same_section=judged.same_section >= YES if judged else None,
            )
        )
    return Evaluation(
        **run.model_dump(
            include={
                "run_id",
                "status",
                "eval_set",
                "tiny",
                "concurrency",
                "model",
                "reasoning_effort",
                "started_at",
                "ended_at",
            }
        ),
        claims=len(rows),
        measures=Measures(**measures(scored, run.totals.wall_seconds)),
        judge_cost=sum(row.cost for row in graded.values()),
        rows=rows,
    )


def load_evaluation(db: Connection, run_id: str) -> Evaluation:
    """Read and score an evaluation, or raise a 404."""
    run = load_run(db, run_id)
    if run.kind != "evaluation":
        raise HTTPException(404, f"No evaluation {run_id}")
    return score(db, run)


@router.get(
    "/api/evaluations", operation_id="list_evaluations", dependencies=[SIGNED_IN]
)
def list_evaluations(db: Db) -> list[EvaluationSummary]:
    """List the evaluations, newest first, with their measures."""
    run_ids = db.scalars(
        select(runs.c.run_id)
        .where(runs.c.kind == "evaluation")
        .order_by(runs.c.position.desc())
    )
    return [
        EvaluationSummary(**load_evaluation(db, run_id).model_dump(exclude={"rows"}))
        for run_id in run_ids.all()
    ]


@router.get(
    "/api/evaluations/{run_id}", operation_id="get_evaluation", dependencies=[SIGNED_IN]
)
def get_evaluation(run_id: str, db: Db) -> Evaluation:
    """Read one evaluation: each claim with the handler's answer beside the agent's."""
    return load_evaluation(db, run_id)
