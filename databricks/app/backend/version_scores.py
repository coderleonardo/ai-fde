"""A version's scores: the averages of the whole-set evaluations rounds ran on it."""

from sqlalchemy import Connection, select

from backend.evaluations import load_evaluation
from backend.models import EvalSet, Measures, VersionScores
from backend.tables import runs

RUNS_NEEDED: dict[EvalSet, int] = {"evaluation": 1, "held_out": 2}


def round_runs(db: Connection, version: int, eval_set: EvalSet) -> list[str]:
    """The finished whole-set evaluations that rounds ran on a version, oldest first."""
    return list(
        db.scalars(
            select(runs.c.run_id)
            .where(
                runs.c.kind == "evaluation",
                runs.c.round_id.is_not(None),
                runs.c.config_version == version,
                runs.c.eval_set == eval_set,
                runs.c.tiny.is_(False),
                runs.c.status == "finished",
            )
            .order_by(runs.c.position)
        )
    )


def average(measured: list[Measures]) -> VersionScores | None:
    """The average of some runs' measures; the grade over the runs that have one."""
    if not measured:
        return None
    totals = {
        name: sum(getattr(m, name) for m in measured) / len(measured)
        for name in Measures.model_fields
        if name != "grade"
    }
    grades = [m.grade for m in measured if m.grade is not None]
    return VersionScores(
        **totals,
        grade=sum(grades) / len(grades) if grades else None,
        runs=len(measured),
    )


def scores(db: Connection, version: int, eval_set: EvalSet) -> VersionScores | None:
    """A version's scores on a set, or none if no round has evaluated it there."""
    measured = [
        load_evaluation(db, run_id).measures
        for run_id in round_runs(db, version, eval_set)
    ]
    return average(measured)


def first_evaluations_needed(db: Connection, version: int) -> list[EvalSet]:
    """The evaluations a version still needs before a round can compare against it:
    one on the evaluation set and two on the held-out set."""
    needed: list[EvalSet] = []
    for eval_set, wanted in RUNS_NEEDED.items():
        have = len(round_runs(db, version, eval_set))
        needed.extend(eval_set for _ in range(wanted - have))
    return needed
