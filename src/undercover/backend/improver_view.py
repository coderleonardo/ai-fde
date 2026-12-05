"""What the improver reads at the start of its work: the results it improves on.

From the evaluation set it sees the claims the current version got wrong and the
right ones it explained least well, beside the handlers' reasons. From the held-out
set it sees only the scores, so a change can't be written for those claims.
"""

from sqlalchemy import Connection, select

from backend.configuration import agent_view
from backend.evaluations import load_evaluation
from backend.models import EvaluationClaim, Round
from backend.rule import RULE
from backend.settings import models_allowed
from backend.spending import spent
from backend.tables import claims, handler_decisions, runs
from backend.version_scores import scores
from backend.versions import current_version, load_version

WEAKEST = 5


def latest_evaluation_set_run(db: Connection, version: int) -> str | None:
    """The latest finished whole-set evaluation of a version on the evaluation set."""
    return db.scalar(
        select(runs.c.run_id)
        .where(
            runs.c.kind == "evaluation",
            runs.c.config_version == version,
            runs.c.eval_set == "evaluation",
            runs.c.tiny.is_(False),
            runs.c.status == "finished",
        )
        .order_by(runs.c.position.desc())
    )


def beside_handler(db: Connection, row: EvaluationClaim) -> dict:
    """One evaluation-set claim, with the agent's answer beside the handler's."""
    label = db.execute(
        select(handler_decisions).where(
            handler_decisions.c.eval_set == "evaluation",
            handler_decisions.c.claim_id == row.source_claim_id,
        )
    ).one()
    summary = db.scalar(
        select(claims.c.summary).where(claims.c.claim_id == row.claim_id)
    )
    return {
        "claim": row.source_claim_id,
        "summary": summary,
        "agent": {
            "decision": row.agent_decision or "no decision recorded",
            "payout": row.agent_payout,
            "reason": row.reasons,
        },
        "handler": {
            "decision": label.decision,
            "payout": label.payout,
            "reason": label.reason,
            "reference": label.reference,
        },
        "judge": {
            "grade": row.grade,
            "letter": row.letter,
            "same_grounds": row.same_grounds,
            "same_section": row.same_section,
        },
    }


def mistakes(db: Connection, version: int) -> dict:
    """The wrong claims and the weakest right ones of a version's latest run on the
    evaluation set."""
    run_id = latest_evaluation_set_run(db, version)
    if run_id is None:
        return {"wrong": [], "explained_least_well": []}
    rows = load_evaluation(db, run_id).rows
    right = [r for r in rows if r.right]
    weakest = sorted(right, key=lambda r: (r.grade is None, r.grade or 0))[:WEAKEST]
    return {
        "wrong": [beside_handler(db, r) for r in rows if not r.right],
        "explained_least_well": [beside_handler(db, r) for r in weakest],
    }


def earlier(round_: Round) -> dict:
    """What an earlier round tried and how it went."""
    return {
        "round": round_.number,
        "recipe_version": round_.recipe_version,
        "version_tried": round_.version_tried,
        "reason": round_.reason,
        "kept": round_.kept,
        "why": round_.why,
        "held_out_before": round_.held_out_before,
        "held_out_after": round_.held_out_after,
        "stage": round_.stage,
    }


def read_results(db: Connection, round_: Round, earlier_rounds: list[Round]) -> dict:
    """Everything the improver reads for a round."""
    version = current_version(db)

    def both_sets(v: int) -> dict:
        return {
            "evaluation_set": scores(db, v, "evaluation"),
            "held_out_set": scores(db, v, "held_out"),
        }

    settings = round_.settings
    return {
        "current_version": agent_view(load_version(db, version)).model_dump(),
        "scores": both_sets(version),
        "evaluation_set": mistakes(db, version),
        "earlier_rounds": [earlier(r) for r in earlier_rounds],
        "objectives_on_the_held_out_set": settings.objectives.model_dump(),
        "noise": settings.noise.model_dump(),
        "tolerance": settings.tolerance.model_dump(),
        "rule": RULE,
        "spending_left": round(
            settings.round_spending_limit - spent(db, round_.round_id), 4
        ),
        "models_allowed": [m.model_dump() for m in models_allowed(db)],
    }
