"""Every call from the backend to the UnderCover Agent's service."""

import logging
import os

import httpx

DEFAULT_URL = "http://127.0.0.1:8002"

log = logging.getLogger(__name__)


class AgentBusy(Exception):
    """The agent's service is already working a dispatch or an evaluation."""


class AgentUnavailable(Exception):
    """The agent's service can't be reached."""


def base_url() -> str:
    """The agent's address, from UNDERCOVER_AGENT, or the local default."""
    return os.getenv("UNDERCOVER_AGENT", DEFAULT_URL)


def post(path: str, body: dict) -> httpx.Response:
    """Call the agent's service."""
    return httpx.post(f"{base_url()}{path}", json=body, timeout=10)


def send(path: str) -> None:
    """Hand work to the agent. If it can't be reached, it picks the work up later."""
    try:
        post(path, {}).raise_for_status()
    except httpx.HTTPError as error:
        log.warning("The agent's service didn't take %s: %s", path, error)


def start(path: str, body: dict) -> None:
    """Ask the agent to start a run, or raise AgentBusy or AgentUnavailable."""
    try:
        response = post(path, body)
    except httpx.TransportError as error:
        raise AgentUnavailable from error
    if response.status_code == httpx.codes.CONFLICT:
        raise AgentBusy(response.json()["detail"])
    response.raise_for_status()


def run_claim(claim_id: str) -> None:
    send(f"/claims/{claim_id}/run")


def resume_claim(claim_id: str) -> None:
    send(f"/claims/{claim_id}/resume")


def start_dispatch(concurrency: int) -> None:
    start("/dispatches", {"concurrency": concurrency})


def start_round(handler_id: str) -> None:
    start("/rounds", {"handler_id": handler_id})


def answer_proposal(
    round_id: str, proposal_id: int, decision: str, reason: str, handler_id: str
) -> None:
    body = {"decision": decision, "reason": reason, "handler_id": handler_id}
    start(f"/rounds/{round_id}/proposals/{proposal_id}/answer", body)


def start_evaluation(concurrency: int, eval_set: str, tiny: bool) -> None:
    body = {"concurrency": concurrency, "eval_set": eval_set, "tiny": tiny}
    start("/evaluations", body)
