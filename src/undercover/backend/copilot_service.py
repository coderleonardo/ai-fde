"""Every call from the app to the UnderCover Copilot.

Each payload carries the handler's sign-in, so nothing here logs a payload.
"""

import os
import time

from backend.agent_runtime import AgentRefused, RuntimeBusy, invoke_runtime, post

DEFAULT_URL = "http://127.0.0.1:8081"
BUSY_TRIES = 3
BUSY_WAIT = 2.0  # seconds between tries while Runtime starts or stops a session


def base_url() -> str:
    """The Copilot's address on the laptop, from UNDERCOVER_COPILOT, or its default."""
    return os.getenv("UNDERCOVER_COPILOT", DEFAULT_URL)


def runtime_arn() -> str | None:
    """The Copilot's runtime on AgentCore Runtime, from UNDERCOVER_COPILOT_RUNTIME."""
    return os.getenv("UNDERCOVER_COPILOT_RUNTIME") or None


def on_runtime(arn: str, payload: dict, conversation_id: str) -> dict:
    """Invoke the Copilot's runtime in the conversation's own session, trying again
    while Runtime is starting or stopping that session."""
    for _ in range(BUSY_TRIES - 1):
        try:
            return invoke_runtime(arn, payload, conversation_id)
        except RuntimeBusy:
            time.sleep(BUSY_WAIT)
    return invoke_runtime(arn, payload, conversation_id)


def start(payload: dict, conversation_id: str) -> None:
    """Ask the Copilot to take a piece of a conversation, or raise AgentRefused,
    AgentNotTaken or AgentMayHaveIt."""
    arn = runtime_arn()
    if arn:
        answer = on_runtime(arn, payload, conversation_id)
    else:
        answer = post(base_url(), payload, {})
    if "refused" in answer:
        raise AgentRefused(answer["refused"])


def take_turn(conversation_id: str, turn_id: str, sign_in: str) -> None:
    payload = {"conversation_id": conversation_id, "turn_id": turn_id}
    start({"operation": "turn", **payload, "sign_in": sign_in}, conversation_id)


def answer(conversation_id: str, turn_id: str, choice: str, sign_in: str) -> None:
    payload = {"conversation_id": conversation_id, "turn_id": turn_id}
    start(
        {"operation": "answer", **payload, "answer": choice, "sign_in": sign_in},
        conversation_id,
    )
