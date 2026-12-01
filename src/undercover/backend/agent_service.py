"""Every call from the backend to the UnderCover Agent, by its operation."""

import logging

from backend.agent_runtime import AgentMayHaveIt, AgentNotTaken, invoke

log = logging.getLogger(__name__)


class AgentRefused(Exception):
    """The agent refused the work, with its reason."""


def start(payload: dict) -> None:
    """Ask the agent to take some work, or raise AgentRefused, AgentNotTaken or
    AgentMayHaveIt."""
    answer = invoke(payload)
    if "refused" in answer:
        raise AgentRefused(answer["refused"])


def send(payload: dict) -> None:
    """Hand the agent work that stands whatever happens to the call, logging a
    warning when it didn't go through."""
    try:
        start(payload)
    except (AgentRefused, AgentNotTaken, AgentMayHaveIt) as error:
        log.warning("The agent didn't take %s: %s", payload, error)


def run_claim(claim_id: str) -> None:
    send({"operation": "run_claim", "claim_id": claim_id})


def resume_claim(claim_id: str) -> None:
    send({"operation": "resume_claim", "claim_id": claim_id})


def work_run(run_id: str) -> None:
    start({"operation": "work_run", "run_id": run_id})


def work_round(round_id: str) -> None:
    start({"operation": "work_round", "round_id": round_id})


def carry_round_on(round_id: str, proposal_id: int) -> None:
    start(
        {
            "operation": "carry_round_on",
            "round_id": round_id,
            "proposal_id": proposal_id,
        }
    )
