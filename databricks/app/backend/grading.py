"""Grading an evaluation's explanations against the handlers' reasons, as it finishes.

With seeding and the evaluations, the only module that reads the handlers' decisions;
the held-out set's reasons go to the judge from here and nowhere else.
"""

import os
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import Connection, insert, select

from backend import judge
from backend.models import EvalSet
from backend.tables import claims, grades, handler_decisions, run_claims

# The AI Gateway rate-limits a burst, so the judge grades a few claims at a time
MAX_CALLS_AT_ONCE = 4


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
        return judge.grade(state(copy, label))
    except Exception:  # noqa: BLE001  an ungraded claim is left out of the average
        return None


def grade_evaluation(db: Connection, run_id: str, eval_set: EvalSet) -> None:
    """Grade every copy an evaluation worked, in parallel, and record the grades.

    Without JUDGE_MODEL, as in a bare laptop run, the judge isn't called and nothing
    is graded. Uncommitted.
    """
    if not os.getenv("JUDGE_MODEL"):
        return
    copies = db.execute(
        select(
            claims.c.claim_id,
            run_claims.c.source_claim_id,
            claims.c.decision,
            claims.c.reasons,
            claims.c.policy_section,
        )
        .join(claims, claims.c.claim_id == run_claims.c.claim_id)
        .where(run_claims.c.run_id == run_id)
    ).all()
    labels = {
        row.claim_id: row
        for row in db.execute(
            select(handler_decisions).where(handler_decisions.c.eval_set == eval_set)
        )
    }
    if not copies:
        return
    with ThreadPoolExecutor(max_workers=min(len(copies), MAX_CALLS_AT_ONCE)) as pool:
        results = list(
            pool.map(lambda c: grade_one(c, labels[c.source_claim_id]), copies)
        )
    graded = [
        {"claim_id": copy.claim_id, "run_id": run_id, **result.__dict__}
        for copy, result in zip(copies, results, strict=True)
        if result is not None
    ]
    if graded:
        db.execute(insert(grades), graded)
