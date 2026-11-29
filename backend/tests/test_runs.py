import httpx
import pytest
from fastapi.testclient import TestClient

from backend import agent_service, main
from backend.tests.signin import as_both, as_handler

client = TestClient(main.app, headers=as_both())
DISPATCH = {
    "concurrency": 3,
    "config_version": 1,
    "model": "qwen/qwen3.8-27b",
    "reasoning_effort": "default",
}


def create() -> str:
    response = client.post("/api/runs/dispatches", json=DISPATCH)
    assert response.status_code == 200
    return response.json()["run_id"]


def take(run_id: str, claim_id: str):
    return client.post(f"/api/runs/{run_id}/claims/{claim_id}")


def start(claim_id: str) -> None:
    client.post(f"/api/claims/{claim_id}/start", json={"thread_id": "t1"})


def decide(claim_id: str, decision: str, payout: float) -> None:
    client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reasons": "The reasons.",
            "policy_section": "3. Trip Delay",
        },
    )


def release(claim_id: str) -> None:
    client.post(f"/api/claims/{claim_id}/release", json={"error": "It broke"})


def run(run_id: str) -> dict:
    return client.get(f"/api/runs/{run_id}").json()


def test_a_dispatch_is_recorded_with_n_and_the_model():
    created = run(create())
    assert created["kind"] == "dispatch"
    assert created["status"] == "running"
    assert created["concurrency"] == 3
    assert created["model"] == "qwen/qwen3.8-27b"
    assert created["reasoning_effort"] == "default"
    assert created["config_version"] == 1
    assert created["eval_set"] is None
    assert created["claims"] == []
    assert created["totals"]["cost"] == 0


def test_n_must_be_from_1_to_25():
    for concurrency in (0, 26):
        body = {**DISPATCH, "concurrency": concurrency}
        assert client.post("/api/runs/dispatches", json=body).status_code == 422


def test_a_run_records_each_claim_it_works_once():
    run_id = create()
    take(run_id, "CLM-1003")
    take(run_id, "CLM-1001")
    assert take(run_id, "CLM-1003").status_code == 200
    claims = run(run_id)["claims"]
    assert [c["claim_id"] for c in claims] == ["CLM-1003", "CLM-1001"]
    assert claims[0]["source_claim_id"] == "CLM-1003"


def test_a_run_cannot_take_a_missing_claim_or_take_one_once_finished():
    run_id = create()
    assert take(run_id, "CLM-9999").status_code == 404
    client.post(f"/api/runs/{run_id}/finish")
    assert take(run_id, "CLM-1001").status_code == 409


def test_the_summary_is_built_from_the_records():
    run_id = create()
    outcomes = {
        "CLM-1001": ("approve", 420),
        "CLM-1002": ("decline", 0),
        "CLM-1003": ("refer", 0),
        "CLM-1004": ("approve", 1250),
    }
    for claim_id, (decision, payout) in outcomes.items():
        take(run_id, claim_id)
        start(claim_id)
        decide(claim_id, decision, payout)
    take(run_id, "CLM-1005")
    start("CLM-1005")
    take(run_id, "CLM-1006")
    for _ in range(2):
        start("CLM-1006")
        release("CLM-1006")
    summary = run(run_id)["summary"]
    assert (summary["approved"], summary["declined"], summary["referred"]) == (2, 1, 1)
    held = summary["awaiting_signoff"]
    assert [(c["claim_id"], c["payout"]) for c in held] == [("CLM-1004", 1250)]
    assert [c["claim_id"] for c in summary["left_for_handler"]] == ["CLM-1006"]
    in_progress = {c["claim_id"] for c in summary["in_progress"]}
    assert in_progress == {"CLM-1001", "CLM-1005"}


def test_the_latest_dispatch():
    assert client.get("/api/dispatches/latest").status_code == 404
    create()
    latest = create()
    assert client.get("/api/dispatches/latest").json()["run_id"] == latest


def test_finishing_and_failing_a_run():
    finished = create()
    assert client.post(f"/api/runs/{finished}/finish").json()["status"] == "finished"
    assert client.post(f"/api/runs/{finished}/finish").status_code == 409
    failed = create()
    response = client.post(f"/api/runs/{failed}/fail", json={"error": "It broke"})
    assert response.json()["status"] == "failed"
    assert response.json()["error"] == "It broke"
    assert response.json()["ended_at"]


def test_runs_left_running_are_stopped():
    finished = create()
    client.post(f"/api/runs/{finished}/finish")
    running = create()
    assert client.post("/api/runs/stop").json() == [running]
    assert run(running)["status"] == "stopped"
    assert run(finished)["status"] == "finished"
    assert client.post("/api/runs/stop").json() == []


def test_a_missing_run_is_a_404():
    assert client.get("/api/runs/RUN-missing").status_code == 404


class Reply:
    """What the agent's service answers, as httpx gives it."""

    def __init__(self, status: int, detail: str = "") -> None:
        self.status_code = status
        self.detail = detail

    def json(self) -> dict:
        return {"detail": self.detail}

    def raise_for_status(self) -> None:
        if self.status_code >= httpx.codes.BAD_REQUEST:
            raise httpx.HTTPError(str(self.status_code))


class Service:
    """A stand-in for the agent's service: it records each call and gives a reply."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.reply: Reply | Exception = Reply(202)

    def post(self, path: str, body: dict) -> Reply:
        self.calls.append((path, body))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture
def service(monkeypatch) -> Service:
    stand_in = Service()
    monkeypatch.setattr(agent_service, "post", stand_in.post)
    return stand_in


def test_starting_a_dispatch_hands_n_to_the_agent_and_writes_nothing(service):
    response = client.post(
        "/api/dispatches", headers=as_handler(), json={"concurrency": 7}
    )
    assert response.status_code == 202
    assert service.calls == [("/dispatches", {"concurrency": 7})]
    assert client.get("/api/dispatches/latest").status_code == 404


def test_a_start_the_agent_refuses_is_a_409(service):
    service.reply = Reply(409, "A dispatch or evaluation is already running")
    response = client.post(
        "/api/dispatches", headers=as_handler(), json={"concurrency": 3}
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "A dispatch or evaluation is already running"


def test_a_start_when_the_agent_is_down_says_so(service):
    service.reply = httpx.ConnectError("Connection refused")
    response = client.post(
        "/api/dispatches", headers=as_handler(), json={"concurrency": 3}
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "The agent's service isn't running"


def test_a_start_needs_n_from_1_to_25(service):
    for concurrency in (0, 26):
        body = {"concurrency": concurrency}
        assert (
            client.post("/api/dispatches", headers=as_handler(), json=body).status_code
            == 422
        )
    assert service.calls == []
