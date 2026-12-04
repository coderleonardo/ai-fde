"""Every call the improver and its rounds make to the UnderCover backend.

A client of its own, apart from agent/api.py, so the claim agent still has no way to
the scores or the handlers' decisions. It shares that module's one request helper.
"""

from agent.api import request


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


def adopt(round_id: str, kind: str) -> dict:
    return request("POST", f"/api/rounds/{round_id}/adopt/{kind}")


def create_round_evaluation(round_id: str, eval_set: str, settings: dict) -> dict:
    body = {"eval_set": eval_set, **settings}
    return request("POST", f"/api/rounds/{round_id}/evaluations", body)


def give_verdict(round_id: str) -> dict:
    return request("POST", f"/api/rounds/{round_id}/verdict")


def record_usage(round_id: str, call: dict) -> dict:
    return request("POST", f"/api/rounds/{round_id}/usage", call)


def heartbeat_round(round_id: str) -> dict:
    return request("POST", f"/api/rounds/{round_id}/heartbeat")


def fail_round(round_id: str, error: str) -> dict:
    return request("POST", f"/api/rounds/{round_id}/fail", {"error": error})
