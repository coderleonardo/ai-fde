"""The UnderCover Agent's service: the backend hands it dispatches, evaluations, the
improver's rounds and claims.

One thing runs at a time: a dispatch, an evaluation or a stretch of the improver's
work, whose own evaluations run inside it. While a round waits for a handler,
dispatches and evaluations can run.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from functools import partial
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent import api, dispatcher, harness, improver, improver_api, tracing

MAX_CONCURRENCY = 25


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Mark runs and rounds a restart cut off as stopped; send waiting traces at the
    end. A round waiting for a handler waits on, with its progress saved.

    Without the agent's key the backend refuses everything, so it doesn't start."""
    if not api.api_key():
        raise RuntimeError("UNDERCOVER_API_KEY is missing from the environment")
    api.stop_runs()
    improver_api.stop_open_rounds()
    yield
    tracing.flush()


app = FastAPI(title="UnderCover Agent", lifespan=lifespan)
run_lock = Lock()  # one dispatch, evaluation or stretch of the improver at a time
running: list[str] = []  # what holds the lock, to say so in a refusal


class DispatchIn(BaseModel):
    concurrency: int = Field(ge=1, le=MAX_CONCURRENCY)


class EvaluationIn(DispatchIn):
    eval_set: Literal["evaluation", "held_out"]
    tiny: bool


class RoundIn(BaseModel):
    handler_id: str


class AnswerIn(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str
    handler_id: str


def take_run_lock(what: str) -> None:
    """Take the lock for some work, or refuse with a 409 that says what's running."""
    if not run_lock.acquire(blocking=False):
        raise HTTPException(409, f"Not now: {running[0]} is running")
    running[:] = [what]


def release_run_lock() -> None:
    running.clear()
    run_lock.release()


def holding_the_lock(work: Callable[[], None]) -> None:
    """Do some work, then let go of the lock whatever happens."""
    try:
        work()
    finally:
        release_run_lock()


def work_run(create: Callable[[], dict], concurrency: int) -> None:
    """Create a run through the backend, dispatch its claims and finish it.

    A run that breaks is marked failed. The lock is released either way.
    """
    try:
        run = create()
        try:
            dispatcher.dispatch(run["run_id"], concurrency)
        except Exception as failure:  # noqa: BLE001  a broken run is marked failed
            api.fail_run(run["run_id"], f"{type(failure).__name__}: {failure}")
            return
        api.finish_run(run["run_id"])
    finally:
        release_run_lock()


def new_dispatch(concurrency: int) -> dict:
    """Record a dispatch through the backend, on the current version."""
    settings = harness.run_settings(api.get_current_configuration())
    return api.create_dispatch(concurrency, settings)


def new_evaluation(evaluation: EvaluationIn) -> dict:
    """Record an evaluation through the backend, on the current version."""
    settings = harness.run_settings(api.get_current_configuration())
    return api.create_evaluation(
        evaluation.concurrency, settings, evaluation.eval_set, evaluation.tiny
    )


@app.post("/dispatches", operation_id="start_dispatch", status_code=202)
def start_dispatch(dispatch: DispatchIn, tasks: BackgroundTasks) -> DispatchIn:
    """Start a dispatch of the queue with N claim agents at once."""
    take_run_lock("a dispatch")
    create = partial(new_dispatch, dispatch.concurrency)
    tasks.add_task(work_run, create, dispatch.concurrency)
    return dispatch


@app.post("/evaluations", operation_id="start_evaluation", status_code=202)
def start_evaluation(evaluation: EvaluationIn, tasks: BackgroundTasks) -> EvaluationIn:
    """Start an evaluation of a labelled set with N claim agents at once."""
    take_run_lock("an evaluation")
    create = partial(new_evaluation, evaluation)
    tasks.add_task(work_run, create, evaluation.concurrency)
    return evaluation


@app.post("/rounds", operation_id="start_round", status_code=202)
def start_round(round_in: RoundIn, tasks: BackgroundTasks) -> RoundIn:
    """Start a round of the improver, for the handler who asked."""
    take_run_lock("a round of the improver")
    tasks.add_task(holding_the_lock, partial(improver.start_round, round_in.handler_id))
    return round_in


@app.post(
    "/rounds/{round_id}/proposals/{proposal_id}/answer",
    operation_id="answer_proposal",
    status_code=202,
)
def answer_proposal(
    round_id: str, proposal_id: int, answer: AnswerIn, tasks: BackgroundTasks
) -> AnswerIn:
    """Record a handler's answer to the improver's proposal, then resume it."""
    take_run_lock("a round of the improver")
    try:
        improver_api.record_decision(
            round_id, proposal_id, answer.decision, answer.handler_id, answer.reason
        )
    except api.Refused as refused:
        release_run_lock()
        raise HTTPException(refused.status, str(refused)) from refused
    resume = partial(improver.resume, round_id, answer.decision, answer.reason)
    tasks.add_task(holding_the_lock, resume)
    return answer


@app.post("/claims/{claim_id}/run", operation_id="run_claim", status_code=202)
def run_claim(claim_id: str, tasks: BackgroundTasks) -> dict[str, str]:
    """Work one waiting claim on a new thread."""
    tasks.add_task(harness.run_claim, claim_id, str(uuid4()))
    return {"claim_id": claim_id}


@app.post("/claims/{claim_id}/resume", operation_id="resume_claim", status_code=202)
def resume_claim(claim_id: str, tasks: BackgroundTasks) -> dict[str, str]:
    """Resume a paused claim with the handler's answer on record."""
    try:
        claim, worker = harness.take_paused(claim_id)
    except harness.NotPaused as refusal:
        raise HTTPException(409, str(refusal)) from refusal
    tasks.add_task(harness.resume, claim, worker)
    return {"claim_id": claim_id}
