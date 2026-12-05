"""Every call from the app to the UnderCover Copilot.

Each payload carries the handler's hand-over, so nothing here logs a payload.
"""

from backend.agent_runtime import AgentRefused, post
from on_databricks import app_auth

COPILOT_APP = "agent-bricks-uc-copilot"
DEFAULT_URL = "http://127.0.0.1:8081"  # agentbricks dev --app-port 8081


def base_url() -> str:
    """The Copilot's address: UNDERCOVER_COPILOT, its app's on Databricks, or the
    local default."""
    return app_auth.address("UNDERCOVER_COPILOT", COPILOT_APP, DEFAULT_URL)


def start(payload: dict, conversation_id: str) -> None:
    """Ask the Copilot to take a piece of a conversation, in the conversation's own
    session, or raise AgentRefused, AgentNotTaken or AgentMayHaveIt."""
    answer = post(base_url(), payload, conversation_id, {})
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
