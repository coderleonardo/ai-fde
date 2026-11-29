"""Every call the improver and its rounds make to the UnderCover backend.

A client of its own, apart from agent/api.py, so the claim agent still has no way to
the scores or the handlers' decisions. It shares that module's one request helper.
"""

from agent.api import request


def create_round(thread_id: str, handler_id: str) -> dict:
    body = {"thread_id": thread_id, "started_by": handler_id}
    return request("POST", "/api/rounds", body)


def get_round(round_id: str) -> dict:
    return request("GET", f"/api/rounds/{round_id}")


def get_instructions(round_id: str) -> str:
    return request("GET", f"/api/rounds/{round_id}/instructions")["instructions"]


def list_first_evaluations(round_id: str) -> list[str]:
    return request("GET", f"/api/rounds/{round_id}/first-evaluations")


def read_results(round_id: str) -> dict:
    return request("GET", f"/api/rounds/{round_id}/results")


def list_models() -> list[dict]:
    return request("GET", "/api/models")


def record_stage(round_id: str, stage: str, progress: int) -> dict:
    body = {"stage": stage, "progress": progress}
    return request("POST", f"/api/rounds/{round_id}/stage", body)


def record_change(round_id: str, change: dict) -> dict:
    return request("POST", f"/api/rounds/{round_id}/changes", change)


def record_recipe(round_id: str, recipe: dict) -> dict:
    return request("POST", f"/api/rounds/{round_id}/recipes", recipe)


def record_decision(
    round_id: str, proposal_id: int, decision: str, handler_id: str, reason: str
) -> dict:
    body = {"decision": decision, "handler_id": handler_id, "reason": reason}
    path = f"/api/rounds/{round_id}/proposals/{proposal_id}/decision"
    return request("POST", path, body)


def adopt(round_id: str, kind: str) -> dict:
    return request("POST", f"/api/rounds/{round_id}/adopt/{kind}")


def create_evaluation(round_id: str, eval_set: str, settings: dict) -> dict:
    body = {"eval_set": eval_set, **settings}
    return request("POST", f"/api/rounds/{round_id}/evaluations", body)


def give_verdict(round_id: str) -> dict:
    return request("POST", f"/api/rounds/{round_id}/verdict")


def record_usage(round_id: str, call: dict) -> dict:
    return request("POST", f"/api/rounds/{round_id}/usage", call)


def stop_open_rounds() -> list[str]:
    return request("POST", "/api/rounds/stop-open")
