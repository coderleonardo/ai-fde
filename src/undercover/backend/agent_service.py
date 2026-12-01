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


def start_dispatch(agents: int) -> None:
    start({"operation": "start_dispatch", "agents": agents})


def start_round(handler_id: str) -> None:
    start({"operation": "start_round", "handler_id": handler_id})


def answer_proposal(
    round_id: str, proposal_id: int, decision: str, reason: str, handler_id: str
) -> None:
    start(
        {
            "operation": "answer_proposal",
            "round_id": round_id,
            "proposal_id": proposal_id,
            "decision": decision,
            "reason": reason,
            "handler_id": handler_id,
        }
    )


def start_evaluation(agents: int, eval_set: str, tiny: bool) -> None:
    start(
        {
            "operation": "start_evaluation",
            "agents": agents,
            "eval_set": eval_set,
            "tiny": tiny,
        }
    )
