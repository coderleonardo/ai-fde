"""Runs of the dispatcher: dispatches of the queue and evaluations, and their claims."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from sqlalchemy import Connection, func, insert, select, update

from backend import agent_service, grading, work
from backend.agent_runtime import AgentMayHaveIt, AgentNotTaken
from backend.auth import AGENT, SIGNED_IN
from backend.claims import MAX_FAILURES, load_claim
from backend.db import Db, now
from backend.models import (
    DispatchIn,
    FailIn,
    Run,
    RunClaim,
    RunKind,
    RunModelIn,
    RunSummary,
    StartDispatchIn,
)
from backend.spending import why_no_more_claims
from backend.tables import claims, run_claims, runs
from backend.usage import run_totals
from backend.versions import current_version, load_version

router = APIRouter()

UNFINISHED = ("waiting", "in_progress")


def run_claims_of(db: Connection, run_id: str) -> list[RunClaim]:
    """A run's claims in the order it took them, with where each stands."""
    rows = db.execute(
        select(
            claims.c.claim_id,
            run_claims.c.source_claim_id,
            claims.c.claim_type,
            claims.c.status,
            claims.c.decision,
            claims.c.payout,
            claims.c.failures,
        )
        .join(claims, claims.c.claim_id == run_claims.c.claim_id)
        .where(run_claims.c.run_id == run_id)
        .order_by(run_claims.c.position)
    ).all()
    return [RunClaim(**row._asdict()) for row in rows]


def left_for_handler(claim: RunClaim) -> bool:
    """Whether the agent gave up on a claim after failing it twice."""
    return claim.decision == "refer" and claim.failures >= MAX_FAILURES


def summarize(taken: list[RunClaim]) -> RunSummary:
    """What a run did, counted from its claims' records, with no model."""
    decided = [c for c in taken if c.decision and not left_for_handler(c)]
    return RunSummary(
        approved=sum(c.decision == "approve" for c in decided),
        declined=sum(c.decision == "decline" for c in decided),
        referred=sum(c.decision == "refer" for c in decided),
        awaiting_signoff=[c for c in taken if c.status == "awaiting_signoff"],
        left_for_handler=[c for c in taken if left_for_handler(c)],
        in_progress=[c for c in taken if c.status == "in_progress"],
    )


def load_run(db: Connection, run_id: str) -> Run:
    """Read a run with its claims, summary and totals, or raise a 404."""
    row = db.execute(select(runs).where(runs.c.run_id == run_id)).first()
    if row is None:
        raise HTTPException(404, f"No run {run_id}")
    taken = run_claims_of(db, run_id)
    values = {k: v for k, v in row._asdict().items() if k != "position"}
    return Run(
        **values,
        claims=taken,
        summary=summarize(taken),
        totals=run_totals(db, run_id),
    )


def running_run(db: Connection, run_id: str) -> Run:
    """Read a run, or raise a 409 unless it is still running."""
    run = load_run(db, run_id)
    if run.status != "running":
        raise HTTPException(409, f"Run {run_id} is {run.status}")
    return run


def set_run(db: Connection, run_id: str, **values: object) -> None:
    """Change some of a run's columns."""
    db.execute(update(runs).where(runs.c.run_id == run_id).values(**values))


def new_run(
    db: Connection, kind: RunKind, run_in: DispatchIn, round_id: str | None
) -> str:
    """Record a new run as running, uncommitted, and return its id.

    An evaluation's input also carries its set and whether it's the tiny claims, and
    a round's evaluation the round it's part of.
    """
    run_id = f"RUN-{uuid4().hex[:8]}"
    db.execute(
        insert(runs).values(
            run_id=run_id,
            position=db.scalar(select(func.count()).select_from(runs)),
            kind=kind,
            status="running",
            round_id=round_id,
            started_at=now(),
            **run_in.model_dump(),
        )
    )
    return run_id


def add_claim(db: Connection, run_id: str, claim_id: str, source_claim_id: str) -> None:
    """Record that a run works a claim, unless it already does. Uncommitted."""
    taken = db.scalar(
        select(func.count())
        .select_from(run_claims)
        .where(run_claims.c.run_id == run_id, run_claims.c.claim_id == claim_id)
    )
    if taken:
        return
    position = db.scalar(
        select(func.count())
        .select_from(run_claims)
        .where(run_claims.c.run_id == run_id)
    )
    db.execute(
        insert(run_claims).values(
            run_id=run_id,
            claim_id=claim_id,
            position=position,
            source_claim_id=source_claim_id,
        )
    )


@contextmanager
def handing_to_the_agent(undo: Callable[[str], None]) -> Iterator[None]:
    """Hand work the app has started to the agent, and turn the agent refusing it,
    not taking it or maybe taking it into a reply for the handler. Work the agent
    didn't take is undone with the reason; work it may have taken is left as it is."""
    try:
        yield
    except agent_service.AgentRefused as refused:
        undo(str(refused))
        raise HTTPException(409, str(refused)) from refused
    except AgentNotTaken as down:
        undo(f"The agent didn't take it: {down}")
        raise HTTPException(503, "The agent isn't answering") from down
    except AgentMayHaveIt as unsure:
        raise HTTPException(
            504,
            "The agent may have started it. Reload the page to see whether it went "
            "through.",
        ) from unsure


def version_settings(db: Connection) -> dict:
    """The current version of the configuration, as a new run records it. The agent
    records the model it works with once it starts."""
    version = load_version(db, current_version(db))
    return {
        "config_version": version.version,
        "model": version.model,
        "reasoning_effort": version.reasoning_effort,
    }


def hand_run_to_the_agent(db: Connection, run_id: str) -> None:
    """Ask the agent to work a run the app has created and committed; a run it
    didn't take is stopped with the reason."""

    def undo(reason: str) -> None:
        work.stop_run(db, run_id, reason)
        db.commit()

    with handing_to_the_agent(undo):
        agent_service.work_run(run_id)


@router.post(
    "/api/dispatches",
    operation_id="start_dispatch",
    status_code=202,
    dependencies=[SIGNED_IN],
)
def start_dispatch(start: StartDispatchIn, db: Db) -> Run:
    """Start a dispatch of the queue with N claim agents at once, which the agent
    works, unless the agent's work is going."""
    work.starting(db)
    dispatch = DispatchIn(concurrency=start.concurrency, **version_settings(db))
    run_id = new_run(db, "dispatch", dispatch, None)
    db.commit()
    hand_run_to_the_agent(db, run_id)
    return load_run(db, run_id)


@router.post(
    "/api/runs/{run_id}/model", operation_id="record_run_model", dependencies=[AGENT]
)
def record_run_model(run_id: str, model: RunModelIn, db: Db) -> Run:
    """Record the model and reasoning effort the agent works a running run with."""
    running_run(db, run_id)
    set_run(db, run_id, **model.model_dump())
    db.commit()
    return load_run(db, run_id)


@router.get("/api/runs/{run_id}", operation_id="get_run", dependencies=[AGENT])
def get_run(run_id: str, db: Db) -> Run:
    """Read a run with its claims, its summary and what it used."""
    return load_run(db, run_id)


@router.get(
    "/api/dispatches/latest",
    operation_id="get_latest_dispatch",
    dependencies=[SIGNED_IN],
)
def get_latest_dispatch(db: Db) -> Run:
    """Read the latest dispatch of the queue."""
    run_id = db.scalar(
        select(runs.c.run_id)
        .where(runs.c.kind == "dispatch")
        .order_by(runs.c.position.desc())
    )
    if run_id is None:
        raise HTTPException(404, "No dispatch yet")
    return load_run(db, run_id)


@router.post(
    "/api/runs/{run_id}/claims/{claim_id}",
    operation_id="add_run_claim",
    dependencies=[AGENT],
)
def add_run_claim(run_id: str, claim_id: str, db: Db) -> Run:
    """Record that a running run works a claim. A repeat counts as done.

    In a round that has been stopped or has spent its limit, no new claim starts.
    """
    run = running_run(db, run_id)
    if run.round_id is not None and (why := why_no_more_claims(db, run.round_id)):
        raise HTTPException(409, why)
    load_claim(db, claim_id)
    add_claim(db, run_id, claim_id, claim_id)
    db.commit()
    return load_run(db, run_id)


@router.post(
    "/api/runs/{run_id}/finish", operation_id="finish_run", dependencies=[AGENT]
)
def finish_run(run_id: str, db: Db) -> Run:
    """Mark a running run as finished, grading an evaluation's explanations first.

    An evaluation that left copies unworked, as when its round's limit cut it short,
    shows as stopped.
    """
    run = running_run(db, run_id)
    status = "finished"
    if run.kind == "evaluation" and run.eval_set is not None:
        grading.grade_evaluation(db, run_id, run.eval_set)
        if any(c.status in UNFINISHED for c in run.claims):
            status = "stopped"
    set_run(db, run_id, status=status, ended_at=now())
    db.commit()
    return load_run(db, run_id)


@router.post("/api/runs/{run_id}/fail", operation_id="fail_run", dependencies=[AGENT])
def fail_run(run_id: str, fail: FailIn, db: Db) -> Run:
    """Mark a run that broke as failed, with the error."""
    running_run(db, run_id)
    set_run(db, run_id, status="failed", error=fail.error, ended_at=now())
    db.commit()
    return load_run(db, run_id)
