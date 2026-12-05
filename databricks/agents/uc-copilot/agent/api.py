"""Every call the agent makes to the UnderCover backend."""

import os
from typing import Any

import httpx

from agent.refusals import Refusal
from on_databricks import app_auth

APP = "undercover"
DEFAULT_URL = "http://127.0.0.1:8000"  # databricks apps run-local
CONNECT_RETRIES = 7  # about 30 seconds of backoff


class Refused(Refusal):
    """The backend refused a request, with its status and reason."""

    def __init__(self, status: int, reason: str) -> None:
        super().__init__(f"Refused ({status}): {reason}")
        self.status = status


def base_url() -> str:
    """The backend's address: UNDERCOVER_API, the undercover app's on Databricks, or
    the local default."""
    return app_auth.address("UNDERCOVER_API", APP, DEFAULT_URL)


def api_key() -> str:
    """The agent's key, from UNDERCOVER_API_KEY, read as each request is sent."""
    return os.getenv("UNDERCOVER_API_KEY", "")


def key_header() -> dict[str, str]:
    return {"X-API-Key": api_key()}


def client() -> httpx.Client:
    """Return a client for the backend.

    It retries a refused connection with a backoff, so the agent's service can start
    alongside the backend, and ride out the backend's reloads.
    """
    transport = httpx.HTTPTransport(retries=CONNECT_RETRIES)
    return httpx.Client(base_url=base_url(), timeout=30, transport=transport)


def send(method: str, path: str, headers: dict[str, str], body: dict | None) -> Any:
    """Call the backend with some headers, through Databricks' proxy as whoever runs
    the code, and return its JSON reply, or raise Refused."""
    with client() as http:
        response = http.request(
            method, path, json=body, headers={**app_auth.headers(), **headers}
        )
    if response.is_error:
        raise Refused(response.status_code, str(response.json()["detail"]))
    return response.json()


def request(method: str, path: str, body: dict | None = None) -> Any:
    """Call the backend as the agent, with its key."""
    return send(method, path, key_header(), body)


def get_current_configuration() -> dict:
    return request("GET", "/api/configuration/current")


def get_configuration_version(version: int) -> dict:
    return request("GET", f"/api/configuration/versions/{version}")


def list_claims() -> list[dict]:
    return request("GET", "/api/claims")


def get_claim(claim_id: str) -> dict:
    return request("GET", f"/api/claims/{claim_id}")


def get_policy(policy_id: str) -> dict:
    return request("GET", f"/api/policies/{policy_id}")


def get_customer(customer_id: str) -> dict:
    return request("GET", f"/api/customers/{customer_id}")


def calculate_payout(claim_id: str, body: dict) -> dict:
    return request("POST", f"/api/claims/{claim_id}/payout", body)


def start_claim(claim_id: str, thread_id: str) -> dict:
    body = {"thread_id": thread_id}
    return request("POST", f"/api/claims/{claim_id}/start", body)


def take_claim(claim_id: str, resuming: bool) -> dict:
    """Take a sent-back claim to decide it again. Raises Refused unless this caller
    is the first."""
    body = {"resuming": resuming}
    return request("POST", f"/api/claims/{claim_id}/take", body)


def heartbeat_claim(claim_id: str) -> dict:
    return request("POST", f"/api/claims/{claim_id}/heartbeat")


def record_step(claim_id: str, kind: str, text: str, detail: dict) -> dict:
    body = {"kind": kind, "text": text, "detail": detail}
    return request("POST", f"/api/claims/{claim_id}/steps", body)


def record_note(claim_id: str, text: str) -> dict:
    """Record a step with no kind of its own, such as the check's result."""
    return record_step(claim_id, "note", text, {})


def record_decision(claim_id: str, decision: dict) -> dict:
    return request("POST", f"/api/claims/{claim_id}/decision", decision)


def pay_claim(claim_id: str, amount: float) -> dict:
    return request("POST", f"/api/claims/{claim_id}/pay", {"amount": amount})


def hold_payment(claim_id: str) -> dict:
    return request("POST", f"/api/claims/{claim_id}/hold")


def release_claim(claim_id: str, error: str) -> dict:
    return request("POST", f"/api/claims/{claim_id}/release", {"error": error})


def get_run(run_id: str) -> dict:
    return request("GET", f"/api/runs/{run_id}")


def add_run_claim(run_id: str, claim_id: str) -> dict:
    return request("POST", f"/api/runs/{run_id}/claims/{claim_id}")


def finish_run(run_id: str) -> dict:
    return request("POST", f"/api/runs/{run_id}/finish")


def fail_run(run_id: str, error: str) -> dict:
    return request("POST", f"/api/runs/{run_id}/fail", {"error": error})


def record_run_model(run_id: str, settings: dict) -> dict:
    """Record the model and effort the agent works a run with."""
    body = {k: settings[k] for k in ("model", "reasoning_effort")}
    return request("POST", f"/api/runs/{run_id}/model", body)


def heartbeat_run(run_id: str) -> dict:
    return request("POST", f"/api/runs/{run_id}/heartbeat")


def record_usage(claim_id: str, run_id: str | None, call: dict) -> dict:
    body = {"run_id": run_id, **call}
    return request("POST", f"/api/claims/{claim_id}/usage", body)


def record_work(
    claim_id: str, run_id: str | None, started_at: str, seconds: float
) -> dict:
    body = {"run_id": run_id, "started_at": started_at, "seconds": seconds}
    return request("POST", f"/api/claims/{claim_id}/work", body)
