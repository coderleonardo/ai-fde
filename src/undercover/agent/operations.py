"""The agent's operations: each payload the app sends, checked, and the work it
starts.

The app creates the runs and rounds and keeps one piece of work going at a time;
the agent works what it's handed, by its id. While it works a run or a round, or a
resumed claim, it tells the app every minute.
"""

from collections.abc import Callable
from functools import partial
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from agent import api, dispatcher, harness, improver, improver_api
from agent.heartbeat import heartbeat

ENDED_STAGES = ("finished", "stopped")
REVIEWED = ("approved", "rejected")

Work = Callable[[], object]


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Health(Operation):
    operation: Literal["health"]


class WorkRun(Operation):
    operation: Literal["work_run"]
    run_id: str


class WorkRound(Operation):
    operation: Literal["work_round"]
    round_id: str


class CarryRoundOn(Operation):
    operation: Literal["carry_round_on"]
    round_id: str
    proposal_id: int


class RunClaim(Operation):
    operation: Literal["run_claim"]
    claim_id: str


class ResumeClaim(Operation):
    operation: Literal["resume_claim"]
    claim_id: str


WorkOrder = WorkRun | WorkRound | CarryRoundOn | RunClaim | ResumeClaim
Payload = Annotated[Health | WorkOrder, Field(discriminator="operation")]
PAYLOAD: TypeAdapter[Payload] = TypeAdapter(Payload)


class Refused(Exception):
    """The agent won't take the work, for the reason given."""


def work_run(run: dict) -> None:
    """Work a dispatch's or an evaluation's claims and finish the run, recording the
    model they're worked with. A run that breaks is marked failed, and only it."""
    run_id = run["run_id"]
    version = api.get_configuration_version(run["config_version"])
    with heartbeat(partial(api.heartbeat_run, run_id)):
        api.record_run_model(run_id, harness.run_settings(version))
        try:
            dispatcher.dispatch(run_id, run["concurrency"])
        except Exception as failure:  # noqa: BLE001  a broken run is marked failed
            api.fail_run(run_id, f"{type(failure).__name__}: {failure}")
            return
        api.finish_run(run_id)


def work_round(round_id: str, work: Work) -> None:
    """Do some of a round's work. A round whose work breaks is stopped, with its
    running evaluation, and only it."""
    with heartbeat(partial(improver_api.heartbeat_round, round_id)):
        try:
            work()
        except Exception as failure:  # noqa: BLE001  a broken round is stopped
            improver_api.fail_round(round_id, f"{type(failure).__name__}: {failure}")


def open_round(round_id: str) -> dict:
    """Read a round, or refuse one that isn't open."""
    round_ = improver_api.get_round(round_id)
    if round_["stage"] in ENDED_STAGES:
        raise Refused(f"Round {round_['number']} is {round_['stage']}")
    return round_


def take(operation: WorkOrder) -> Work:
    """Check an operation and take its work, or raise Refused. The work runs once
    the agent has answered."""
    match operation:
        case WorkRun(run_id=run_id):
            run = api.get_run(run_id)
            if run["status"] != "running":
                raise Refused(f"Run {run_id} is {run['status']}")
            return partial(work_run, run)
        case WorkRound(round_id=round_id):
            open_round(round_id)
            start = partial(improver.start_round, round_id)
            return partial(work_round, round_id, start)
        case CarryRoundOn(round_id=round_id, proposal_id=proposal_id):
            round_ = open_round(round_id)
            if not any(
                p["proposal_id"] == proposal_id and p["status"] in REVIEWED
                for p in round_["proposals"]
            ):
                raise Refused(f"Proposal {proposal_id} has no review to carry on with")
            carry_on = partial(improver.carry_on, round_id, proposal_id)
            return partial(work_round, round_id, carry_on)
        case RunClaim(claim_id=claim_id):
            return partial(harness.run_claim, claim_id, str(uuid4()))
        case ResumeClaim(claim_id=claim_id):
            try:
                claim, worker = harness.take_paused(claim_id)
            except harness.NotPaused as refusal:
                raise Refused(str(refusal)) from refusal
            return partial(harness.resume, claim, worker)
