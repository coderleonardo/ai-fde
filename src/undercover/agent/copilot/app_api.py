"""Every call the Copilot makes to the UnderCover app, with the sign-in of the handler
it works for, and never the agent's key: the app treats a request with the key as
the agent's, which could record a decision or pay a claim."""

from typing import Any
from urllib.parse import quote

from agent import api


def request(sign_in: str, method: str, path: str, body: dict | None = None) -> Any:
    """Call the app as the handler, or raise api.Refused."""
    return api.send(method, path, {"Authorization": f"Bearer {sign_in}"}, body)


def me(sign_in: str) -> dict:
    return request(sign_in, "GET", "/api/me")


def get_conversation(sign_in: str, conversation_id: str) -> dict:
    return request(sign_in, "GET", f"/api/conversations/{conversation_id}")


def list_claims(sign_in: str) -> list[dict]:
    return request(sign_in, "GET", "/api/claims")


def get_claim(sign_in: str, claim_id: str) -> dict:
    return request(sign_in, "GET", f"/api/claims/{claim_id}")


def list_steps(sign_in: str, claim_id: str) -> list[dict]:
    return request(sign_in, "GET", f"/api/claims/{claim_id}/steps")


def get_policy(sign_in: str, policy_id: str) -> dict:
    return request(sign_in, "GET", f"/api/policies/{policy_id}")


def get_customer(sign_in: str, customer_id: str) -> dict:
    return request(sign_in, "GET", f"/api/customers/{customer_id}")


def find_customers(sign_in: str, name: str) -> list[dict]:
    return request(sign_in, "GET", f"/api/customers/search?name={quote(name)}")


def get_latest_dispatch(sign_in: str) -> dict:
    return request(sign_in, "GET", "/api/dispatches/latest")


def get_run(sign_in: str, run_id: str) -> dict:
    return request(sign_in, "GET", f"/api/runs/{run_id}")


def list_evaluations(sign_in: str) -> list[dict]:
    """The evaluations' summaries with their measures. The Copilot never reads one
    evaluation in full, which holds the handlers' decisions."""
    return request(sign_in, "GET", "/api/evaluations")


def get_settings(sign_in: str) -> dict:
    return request(sign_in, "GET", "/api/settings")


def count_payouts_over_limit(sign_in: str) -> dict:
    return request(sign_in, "GET", "/api/payouts/over-limit")


def start_dispatch(sign_in: str, agents: int) -> dict:
    return request(sign_in, "POST", "/api/dispatches", {"concurrency": agents})


def start_evaluation(sign_in: str, agents: int, eval_set: str, tiny: bool) -> dict:
    body = {"concurrency": agents, "eval_set": eval_set, "tiny": tiny}
    return request(sign_in, "POST", "/api/evaluations", body)


def send_back(sign_in: str, claim_id: str, note: str) -> dict:
    path = f"/api/claims/{claim_id}/send-back"
    return request(sign_in, "POST", path, {"note": note})


def sign_off(sign_in: str, claim_id: str) -> dict:
    return request(sign_in, "POST", f"/api/claims/{claim_id}/sign-off")


# What the Copilot records about its own work, on the handler's conversation.


def turn_path(conversation_id: str, turn_id: str) -> str:
    return f"/api/conversations/{conversation_id}/turns/{turn_id}"


def record_step(sign_in: str, conversation_id: str, turn_id: str, step: dict) -> dict:
    path = f"{turn_path(conversation_id, turn_id)}/steps"
    return request(sign_in, "POST", path, step)


def finish_step(sign_in: str, conversation_id: str, step_id: int, end: dict) -> dict:
    path = f"/api/conversations/{conversation_id}/steps/{step_id}/end"
    return request(sign_in, "POST", path, end)


def record_usage(sign_in: str, conversation_id: str, turn_id: str, call: dict) -> dict:
    path = f"{turn_path(conversation_id, turn_id)}/usage"
    return request(sign_in, "POST", path, call)


def finish_turn(sign_in: str, conversation_id: str, turn_id: str, answer: str) -> dict:
    path = f"{turn_path(conversation_id, turn_id)}/finish"
    return request(sign_in, "POST", path, {"answer": answer})


def pause_turn(sign_in: str, conversation_id: str, turn_id: str, card: dict) -> dict:
    path = f"{turn_path(conversation_id, turn_id)}/pause"
    return request(sign_in, "POST", path, card)


def fail_turn(sign_in: str, conversation_id: str, turn_id: str, error: str) -> dict:
    path = f"{turn_path(conversation_id, turn_id)}/fail"
    return request(sign_in, "POST", path, {"error": error})
