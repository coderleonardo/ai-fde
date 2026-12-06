"""Grading an evaluation's explanations against the handlers' reasons.

Each copy is graded as soon as the agent decides it, in the background, so the
judge's calls spread over the run instead of arriving as one burst the AI Gateway
rate-limits. When the evaluation finishes, the copies still without a grade are
graded then: the undecided ones as an F, and any the background didn't reach.

With seeding and the evaluations, the only module that reads the handlers' decisions;
the held-out set's reasons go to the judge from here and nowhere else.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

from sqlalchemy import Connection, exc, insert, select

from backend import judge
from backend.db import engine
from backend.models import EvalSet
from backend.tables import claims, grades, handler_decisions, run_claims, runs

# The AI Gateway rate-limits a burst, so the app asks the judge about a few claims
# at a time, across every evaluation
MAX_CALLS_AT_ONCE = 4
calls = BoundedSemaphore(MAX_CALLS_AT_ONCE)


def state(copy, label) -> dict:
    """What the judge compares: the handler's answer beside the agent's."""
    return {
        "handler": {
            "decision": label.decision,
            "reason": label.reason,
            "reference": label.reference,
        },
        "agent": {
            "decision": copy.decision,
            "rationale": copy.reasons,
            "section": copy.policy_section,
        },
    }


def grade_one(copy, label) -> judge.Grade | None:
    """Grade one copy: an F without asking when the agent didn't decide it, and no
    grade when the judge couldn't give one."""
    if copy.decision is None:
        return judge.FAIL
    try:
        with calls:
            return judge.grade(state(copy, label))
    except Exception:  # noqa: BLE001  an ungraded claim is left out of the average
        return None


def ungraded(db: Connection, run_id: str, eval_set: str, claim_id: str | None):
    """An evaluation's copies without a grade yet, each with the handler's decision
    on the claim it copies: all of them, or just one."""
    query = (
        select(
            claims.c.claim_id,
            run_claims.c.source_claim_id,
            claims.c.decision,
            claims.c.reasons,
            claims.c.policy_section,
        )
        .join(claims, claims.c.claim_id == run_claims.c.claim_id)
        .outerjoin(grades, grades.c.claim_id == run_claims.c.claim_id)
        .where(run_claims.c.run_id == run_id, grades.c.claim_id.is_(None))
    )
    if claim_id is not None:
        query = query.where(run_claims.c.claim_id == claim_id)
    copies = db.execute(query).all()
    labels = {
        row.claim_id: row
        for row in db.execute(
            select(handler_decisions).where(handler_decisions.c.eval_set == eval_set)
        )
    }
    return [(copy, labels[copy.source_claim_id]) for copy in copies]


def ask(pairs) -> list[judge.Grade | None]:
    """The judge's grade for each copy, asked in parallel."""
    if not pairs:
        return []
    with ThreadPoolExecutor(max_workers=min(len(pairs), MAX_CALLS_AT_ONCE)) as pool:
        return list(pool.map(lambda pair: grade_one(*pair), pairs))


def record(db: Connection, run_id: str, pairs, results) -> None:
    """Record the grades the judge gave, each once: a copy graded meanwhile keeps
    the grade it has. Uncommitted."""
    for (copy, _), result in zip(pairs, results, strict=True):
        if result is None:
            continue
        try:
            with db.begin_nested():
                db.execute(
                    insert(grades),
                    {"claim_id": copy.claim_id, "run_id": run_id, **result.__dict__},
                )
        except exc.IntegrityError:
            continue


def grade_evaluation(db: Connection, run_id: str, eval_set: EvalSet) -> None:
    """Grade the copies of a finishing evaluation that have no grade yet, and record
    the grades.

    Without JUDGE_MODEL, as in a bare laptop run, the judge isn't called and nothing
    is graded. Uncommitted.
    """
    if not os.getenv("JUDGE_MODEL"):
        return
    pairs = ungraded(db, run_id, eval_set, None)
    record(db, run_id, pairs, ask(pairs))


def grade_decided(claim_id: str) -> None:
    """Grade a copy the agent has just decided, in the background, if it belongs to
    an evaluation. The judge is asked with no connection held, since the app's pool
    is small."""
    if not os.getenv("JUDGE_MODEL"):
        return
    with engine().connect() as db:
        run = db.execute(
            select(runs.c.run_id, runs.c.eval_set)
            .join(claims, claims.c.evaluation_id == runs.c.run_id)
            .where(claims.c.claim_id == claim_id)
        ).first()
        if run is None or run.eval_set is None:
            return
        pairs = ungraded(db, run.run_id, run.eval_set, claim_id)
    results = ask(pairs)
    with engine().begin() as db:
        record(db, run.run_id, pairs, results)
