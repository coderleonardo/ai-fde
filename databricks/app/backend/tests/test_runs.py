import pytest
from fastapi.testclient import TestClient

from backend import agent_service, main
from backend.agent_runtime import AgentMayHaveIt, AgentNotTaken
from backend.tests import decisions, runs_helpers
from backend.tests.signin import as_both, as_handler

client = TestClient(main.app, headers=as_both())


def create() -> str:
    return runs_helpers.new_dispatch(3)["run_id"]


def take(run_id: str, claim_id: str):
    return client.post(f"/api/runs/{run_id}/claims/{claim_id}")


def start(claim_id: str) -> None:
    client.post(f"/api/claims/{claim_id}/start", json={"thread_id": "t1"})


def decide(claim_id: str, decision: str, payout: float) -> None:
    decisions.decide(client, claim_id, decision, payout)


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
    runs_helpers.finish(create())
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


def test_a_missing_run_is_a_404():
    assert client.get("/api/runs/RUN-missing").status_code == 404


class Agent:
    """A stand-in for the agent: it records each payload and gives an answer, or
    raises."""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.answer: dict | Exception = {"accepted": True}

    def invoke(self, payload: dict) -> dict:
        self.calls.append(payload)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def service(monkeypatch) -> Agent:
    stand_in = Agent()
    monkeypatch.setattr(agent_service, "invoke", stand_in.invoke)
    return stand_in


def ask_for_dispatch(concurrency: int = 3):
    return client.post(
        "/api/dispatches", headers=as_handler(), json={"concurrency": concurrency}
    )


def test_starting_a_dispatch_creates_it_and_hands_it_to_the_agent(service):
    response = ask_for_dispatch(7)
    assert response.status_code == 202
    run = response.json()
    assert (run["kind"], run["status"], run["concurrency"]) == (
        "dispatch",
        "running",
        7,
    )
    assert (run["config_version"], run["model"]) == (1, "qwen/qwen3.8-27b")
    assert service.calls == [{"operation": "work_run", "run_id": run["run_id"]}]
    assert client.get("/api/dispatches/latest").json()["run_id"] == run["run_id"]


def test_a_start_the_agent_refuses_is_a_409_and_the_run_is_stopped(service):
    service.answer = {"refused": "Run RUN-1 is finished"}
    response = ask_for_dispatch()
    assert response.status_code == 409
    assert response.json()["detail"] == "Run RUN-1 is finished"
    run = client.get("/api/dispatches/latest").json()
    assert (run["status"], run["stop_reason"]) == ("stopped", "Run RUN-1 is finished")
    service.answer = {"accepted": True}
    assert ask_for_dispatch().status_code == 202, "the stopped run holds nothing up"


def test_a_start_the_agent_didnt_take_is_stopped_with_the_reason(service):
    service.answer = AgentNotTaken("Connection refused")
    response = ask_for_dispatch()
    assert response.status_code == 503
    assert response.json()["detail"] == "The agent isn't answering"
    run = client.get("/api/dispatches/latest").json()
    assert run["status"] == "stopped"
    assert run["stop_reason"] == "The agent didn't take it: Connection refused"


def test_a_start_the_agent_may_have_taken_is_left_running(service):
    service.answer = AgentMayHaveIt("Read timed out")
    response = ask_for_dispatch()
    assert response.status_code == 504
    assert response.json()["detail"].endswith(
        "Reload the page to see whether it went through."
    )
    assert client.get("/api/dispatches/latest").json()["status"] == "running"


def test_a_start_needs_n_from_1_to_25(service):
    for concurrency in (0, 26):
        body = {"concurrency": concurrency}
        assert (
            client.post("/api/dispatches", headers=as_handler(), json=body).status_code
            == 422
        )
    assert service.calls == []
