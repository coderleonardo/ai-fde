"""One piece of the agent's work at a time: a dispatch, an evaluation, or a round of
the improver while it works. The app keeps to it, since the agent works each piece
on a thread of its own, beside the others. Work the agent hasn't spoken of for five
minutes counts as stopped, which the app notes when the next piece starts.

Resuming a claim isn't a piece of work in this sense, and runs beside anything.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException
from sqlalchemy import Connection, func, select, update

from backend.agent_runtime import AgentMayHaveIt, AgentNotTaken, AgentRefused
from backend.auth import AGENT
from backend.db import Db, now
from backend.models import ENDED_STAGES, WAITING_STAGES, FailIn
from backend.tables import locks, proposals, rounds, runs

router = APIRouter()

AGENT_WORK = "agent_work"  # the lock's one row
QUIET_AFTER = timedelta(minutes=5)
STOPPED_ANSWERING = "The agent stopped answering"
KINDS = {"dispatch": "a dispatch", "evaluation": "an evaluation"}


def quiet(*heard: str | None) -> bool:
    """Whether the agent's latest word on some work is over five minutes old.

    Each time is when the app started the work or last heard from the agent about
    it; the latest counts."""
    latest = max(datetime.fromisoformat(t) for t in heard if t is not None)
    return datetime.now(UTC) - latest > QUIET_AFTER


def stop_run(db: Connection, run_id: str, reason: str) -> None:
    """Mark a running run stopped, with the reason. Uncommitted."""
    db.execute(
        update(runs)
        .where(runs.c.run_id == run_id, runs.c.status == "running")
        .values(status="stopped", stop_reason=reason, ended_at=now())
    )


def stop_round(db: Connection, round_id: str, reason: str) -> None:
    """Mark an open round stopped, with the reason, and its running evaluation with
    it. Uncommitted."""
    db.execute(
        update(rounds)
        .where(rounds.c.round_id == round_id, rounds.c.stage.not_in(ENDED_STAGES))
        .values(stage="stopped", stop_reason=reason, ended_at=now())
    )
    db.execute(
        update(runs)
        .where(runs.c.round_id == round_id, runs.c.status == "running")
        .values(status="stopped", stop_reason=reason, ended_at=now())
    )


def working_rounds(db: Connection) -> list:
    """The rounds the improver is working on: open, with no proposal waiting."""
    return list(
        db.execute(
            select(rounds).where(
                rounds.c.stage.not_in((*ENDED_STAGES, *WAITING_STAGES))
            )
        )
    )


def running_runs(db: Connection) -> list:
    """The dispatches and evaluations running outside a round; a round's evaluations
    are its own work."""
    return list(
        db.execute(
            select(runs).where(runs.c.status == "running", runs.c.round_id.is_(None))
        )
    )


def reviewed_at(db: Connection, round_id: str) -> str | None:
    """When a handler last reviewed one of a round's proposals, which set it working."""
    return db.scalar(
        select(func.max(proposals.c.decided_at)).where(proposals.c.round_id == round_id)
    )


def stop_quiet_work(db: Connection) -> None:
    """Mark stopped the work the agent has been quiet on for five minutes."""
    for run in running_runs(db):
        if quiet(run.started_at, run.heard_at):
            stop_run(db, run.run_id, STOPPED_ANSWERING)
    for round_ in working_rounds(db):
        if quiet(round_.started_at, round_.heard_at, reviewed_at(db, round_.round_id)):
            stop_round(db, round_.round_id, STOPPED_ANSWERING)


def work_going(db: Connection) -> str | None:
    """What piece of the agent's work is going, if any, as a refusal names it."""
    if going := running_runs(db):
        return f"{KINDS[going[0].kind]} is running"
    if working := working_rounds(db):
        return f"round {working[0].position + 1} of the improver is working"
    return None


def starting(db: Connection) -> None:
    """Before a start: take the lock, mark quiet work stopped, and refuse with a 409
    that names the work still going. The caller writes its own work and commits,
    which lets go of the lock.

    The lock is a conditional update of one row, which holds on SQLite and on
    Postgres in Lakebase, so two starts take turns.
    """
    db.execute(update(locks).where(locks.c.name == AGENT_WORK).values(taken_at=now()))
    stop_quiet_work(db)
    if (going := work_going(db)) is not None:
        db.commit()  # keep the quiet work stopped
        raise HTTPException(409, f"Not now: {going}")


@contextmanager
def handing_to_the_agent(
    undo: Callable[[str], None], who: str = "The agent"
) -> Iterator[None]:
    """Hand work the app has started to an agent app, the claim agent or the Copilot,
    and turn its refusing it, not taking it or maybe taking it into a reply for the
    handler. Work it didn't take is undone with the reason; work it may have taken
    is left as it is."""
    try:
        yield
    except AgentRefused as refused:
        undo(str(refused))
        raise HTTPException(409, str(refused)) from refused
    except AgentNotTaken as down:
        undo(f"{who} didn't take it: {down}")
        raise HTTPException(503, f"{who} isn't answering") from down
    except AgentMayHaveIt as unsure:
        raise HTTPException(
            504,
            f"{who} may have started it. Reload the page to see whether it went "
            "through.",
        ) from unsure


@router.post(
    "/api/runs/{run_id}/heartbeat", operation_id="heartbeat_run", dependencies=[AGENT]
)
def heartbeat_run(run_id: str, db: Db) -> dict[str, str]:
    """Record that the agent is still working a run."""
    db.execute(update(runs).where(runs.c.run_id == run_id).values(heard_at=now()))
    db.commit()
    return {"run_id": run_id}


@router.post(
    "/api/rounds/{round_id}/heartbeat",
    operation_id="heartbeat_round",
    dependencies=[AGENT],
)
def heartbeat_round(round_id: str, db: Db) -> dict[str, str]:
    """Record that the agent is still working a round, and its evaluation."""
    db.execute(
        update(rounds).where(rounds.c.round_id == round_id).values(heard_at=now())
    )
    db.commit()
    return {"round_id": round_id}


@router.post(
    "/api/rounds/{round_id}/fail", operation_id="fail_round", dependencies=[AGENT]
)
def fail_round(round_id: str, fail: FailIn, db: Db) -> dict[str, str]:
    """Stop a round the agent's work on failed, with its running evaluation."""
    stop_round(db, round_id, fail.error)
    db.commit()
    return {"round_id": round_id}
