"""What a round of the improver spends: its own calls, its evaluations and the judge."""

from sqlalchemy import Connection, func, select

from backend.models import ENDED_STAGES, Settings
from backend.settings import models_allowed
from backend.tables import grades, improver_usage, rounds, run_claims, runs, usage


def total(db: Connection, column, *where) -> float:
    """The sum of a column over the rows that match, or 0 when none do."""
    query = select(func.coalesce(func.sum(column), 0)).where(*where)
    return float(db.execute(query).scalar_one())


def spent(db: Connection, round_id: str) -> float:
    """Everything a round has spent so far."""
    in_runs = select(runs.c.run_id).where(runs.c.round_id == round_id)
    return (
        total(db, improver_usage.c.cost, improver_usage.c.round_id == round_id)
        + total(db, usage.c.cost, usage.c.run_id.in_(in_runs))
        + total(db, grades.c.cost, grades.c.run_id.in_(in_runs))
    )


def why_no_more_claims(db: Connection, round_id: str) -> str | None:
    """Why a round's evaluations may start no more claims: stopped or out of money."""
    row = db.execute(
        select(rounds.c.stage, rounds.c.settings).where(rounds.c.round_id == round_id)
    ).one()
    if row.stage in ENDED_STAGES:
        return f"The round is {row.stage}"
    limit = Settings.model_validate_json(row.settings).round_spending_limit
    if spent(db, round_id) >= limit:
        return "The round has spent its limit"
    return None


def highest_cost_per_claim(db: Connection, model: str) -> float | None:
    """The most any run on a model has cost for each claim, the judge included."""
    highest = None
    for run_id in db.scalars(select(runs.c.run_id).where(runs.c.model == model)).all():
        claims = db.execute(
            select(func.count())
            .select_from(run_claims)
            .where(run_claims.c.run_id == run_id)
        ).scalar_one()
        cost = total(db, usage.c.cost, usage.c.run_id == run_id) + total(
            db, grades.c.cost, grades.c.run_id == run_id
        )
        if claims and (highest is None or cost / claims > highest):
            highest = cost / claims
    return highest


def estimate(db: Connection, model: str, claims: int, current_model: str) -> float:
    """What an evaluation of some claims on a model is likely to cost.

    For a model with no runs yet, the current model's cost, scaled by the larger of
    the ratios of their input and output prices.
    """
    per_claim = highest_cost_per_claim(db, model)
    if per_claim is not None:
        return claims * per_claim
    current = highest_cost_per_claim(db, current_model) or 0.0
    prices = {m.model: m for m in models_allowed(db)}
    new, old = prices.get(model), prices.get(current_model)
    if new is None or old is None or not (old.input_price and old.output_price):
        return claims * current
    ratio = max(new.input_price / old.input_price, new.output_price / old.output_price)
    return claims * current * ratio
