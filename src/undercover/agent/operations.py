"""The agent's operations: each payload the app sends, checked, and the work it
starts.

One thing runs at a time: a dispatch, an evaluation or a stretch of the improver's
work, whose own evaluations run inside it. While a round waits for a handler,
dispatches and evaluations can run. Running or resuming one claim runs beside
anything.
"""

from collections.abc import Callable
from functools import partial
from threading import Lock
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from agent import api, dispatcher, harness, improver, improver_api

MAX_AGENTS = 25

Work = Callable[[], object]


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Health(Operation):
    operation: Literal["health"]


class StartDispatch(Operation):
    operation: Literal["start_dispatch"]
    agents: int = Field(ge=1, le=MAX_AGENTS)


class StartEvaluation(Operation):
    operation: Literal["start_evaluation"]
    agents: int = Field(ge=1, le=MAX_AGENTS)
    eval_set: Literal["evaluation", "held_out"]
    tiny: bool


class StartRound(Operation):
    operation: Literal["start_round"]
    handler_id: str


class AnswerProposal(Operation):
    operation: Literal["answer_proposal"]
    round_id: str
    proposal_id: int
    decision: Literal["approve", "reject"]
    reason: str
    handler_id: str


class RunClaim(Operation):
    operation: Literal["run_claim"]
    claim_id: str


class ResumeClaim(Operation):
    operation: Literal["resume_claim"]
    claim_id: str


WorkOrder = (
    StartDispatch
    | StartEvaluation
    | StartRound
    | AnswerProposal
    | RunClaim
    | ResumeClaim
)
Payload = Annotated[Health | WorkOrder, Field(discriminator="operation")]
PAYLOAD: TypeAdapter[Payload] = TypeAdapter(Payload)


class Refused(Exception):
    """The agent won't take the work, for the reason given."""


run_lock = Lock()  # one dispatch, evaluation or stretch of the improver at a time
running: list[str] = []  # what holds the lock, to say so in a refusal


def take_run_lock(what: str) -> None:
    """Take the lock for some work, or refuse, saying what's running."""
    if not run_lock.acquire(blocking=False):
        raise Refused(f"Not now: {running[0]} is running")
    running[:] = [what]


def release_run_lock() -> None:
    running.clear()
    run_lock.release()


def holding_the_lock(work: Work) -> None:
    """Do some work, then let go of the lock whatever happens."""
    try:
        work()
    finally:
        release_run_lock()


def work_run(create: Callable[[], dict], agents: int) -> None:
    """Create a run through the backend, dispatch its claims and finish it. A run
    that breaks is marked failed."""
    run = create()
    try:
        dispatcher.dispatch(run["run_id"], agents)
    except Exception as failure:  # noqa: BLE001  a broken run is marked failed
        api.fail_run(run["run_id"], f"{type(failure).__name__}: {failure}")
        return
    api.finish_run(run["run_id"])


def new_dispatch(agents: int) -> dict:
    """Record a dispatch through the backend, on the current version."""
    settings = harness.run_settings(api.get_current_configuration())
    return api.create_dispatch(agents, settings)


def new_evaluation(evaluation: StartEvaluation) -> dict:
    """Record an evaluation through the backend, on the current version."""
    settings = harness.run_settings(api.get_current_configuration())
    return api.create_evaluation(
        evaluation.agents, settings, evaluation.eval_set, evaluation.tiny
    )


def take(operation: WorkOrder) -> Work:
    """Check an operation and take its work, or raise Refused. The work runs once
    the agent has answered."""
    match operation:
        case StartDispatch(agents=agents):
            take_run_lock("a dispatch")
            run = partial(work_run, partial(new_dispatch, agents), agents)
            return partial(holding_the_lock, run)
        case StartEvaluation(agents=agents):
            take_run_lock("an evaluation")
            run = partial(work_run, partial(new_evaluation, operation), agents)
            return partial(holding_the_lock, run)
        case StartRound(handler_id=handler_id):
            take_run_lock("a round of the improver")
            return partial(holding_the_lock, partial(improver.start_round, handler_id))
        case AnswerProposal():
            return answer_proposal(operation)
        case RunClaim(claim_id=claim_id):
            return partial(harness.run_claim, claim_id, str(uuid4()))
        case ResumeClaim(claim_id=claim_id):
            try:
                claim, worker = harness.take_paused(claim_id)
            except harness.NotPaused as refusal:
                raise Refused(str(refusal)) from refusal
            return partial(harness.resume, claim, worker)


def answer_proposal(answer: AnswerProposal) -> Work:
    """Record a handler's answer to the improver's proposal; the work resumes it."""
    take_run_lock("a round of the improver")
    try:
        improver_api.record_decision(
            answer.round_id,
            answer.proposal_id,
            answer.decision,
            answer.handler_id,
            answer.reason,
        )
    except api.Refused as refused:
        release_run_lock()
        raise Refused(str(refused)) from refused
    resume = partial(improver.resume, answer.round_id, answer.decision, answer.reason)
    return partial(holding_the_lock, resume)
