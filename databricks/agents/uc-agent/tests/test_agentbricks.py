import base64
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent import agentbricks, dispatcher, harness, improver, improver_api, readiness
from backend.main import app as backend
from backend.tests import runs_helpers
from backend.tests.signin import API_KEY, as_both, as_handler
from on_databricks import workspace

db = TestClient(backend, headers=as_both())


@pytest.fixture(autouse=True)
def not_ready_yet():
    """Each test's agent starts as a fresh process does, not yet ready."""
    readiness.get_ready.cache_clear()
    readiness.fetch_secrets.cache_clear()
    yield
    readiness.get_ready.cache_clear()
    readiness.fetch_secrets.cache_clear()


@pytest.fixture(autouse=True)
def inline(monkeypatch) -> list[str]:
    """Run the work the agent takes at once, in the test, and note its name."""
    started: list[str] = []

    def run(name: str, work) -> None:
        started.append(name)
        work()

    monkeypatch.setattr(agentbricks, "in_background", run)
    return started


@pytest.fixture
def calls(monkeypatch) -> list[tuple]:
    made: list[tuple] = []
    monkeypatch.setattr(harness, "run_claim", lambda *args: made.append(("run", *args)))
    monkeypatch.setattr(
        dispatcher, "dispatch", lambda *args: made.append(("dispatch", *args))
    )
    return made


def send(payload: dict) -> dict:
    return agentbricks.answer(payload)


def test_the_health_check_answers_healthy():
    assert send({"operation": "health"}) == {"healthy": True}


def test_running_a_claim(calls, inline):
    assert send({"operation": "run_claim", "claim_id": "CLM-1001"}) == {
        "accepted": True
    }
    assert inline == ["run_claim"]
    assert calls[0][:2] == ("run", "CLM-1001")
    assert calls[0][2]


def test_resuming_a_paused_claim(monkeypatch):
    resumed = []
    monkeypatch.setattr(harness, "take_paused", lambda claim_id: (claim_id, "worker"))
    monkeypatch.setattr(harness, "resume", lambda *args: resumed.append(args))
    payload = {"operation": "resume_claim", "claim_id": "CLM-1001"}
    assert send(payload) == {"accepted": True}
    assert resumed == [("CLM-1001", "worker")]


def test_a_claim_that_isnt_paused_is_refused(calls):
    payload = {"operation": "resume_claim", "claim_id": "CLM-1001"}
    assert send(payload) == {
        "refused": "CLM-1001 has no handler's answer to resume with"
    }
    assert calls == []


def test_a_run_the_app_created_is_worked_and_finished(calls):
    run = runs_helpers.new_dispatch(3)
    assert send({"operation": "work_run", "run_id": run["run_id"]}) == {
        "accepted": True
    }
    assert calls == [("dispatch", run["run_id"], 3)]
    worked = db.get(f"/api/runs/{run['run_id']}").json()
    assert worked["status"] == "finished"
    assert worked["model"] == harness.free_model()


def test_a_run_that_isnt_running_is_refused(calls):
    run = runs_helpers.new_dispatch(1)
    runs_helpers.finish(run["run_id"])
    payload = {"operation": "work_run", "run_id": run["run_id"]}
    assert send(payload) == {"refused": f"Run {run['run_id']} is finished"}
    assert calls == []


def test_a_failed_run_is_marked_failed(monkeypatch):
    def broken(run_id: str, agents: int) -> None:
        raise RuntimeError("The backend went away")

    monkeypatch.setattr(dispatcher, "dispatch", broken)
    run = runs_helpers.new_dispatch(2)
    send({"operation": "work_run", "run_id": run["run_id"]})
    failed = db.get(f"/api/runs/{run['run_id']}").json()
    assert failed["status"] == "failed"
    assert failed["error"] == "RuntimeError: The backend went away"


def start_a_round() -> str:
    response = db.post("/api/rounds/start", headers=as_handler())
    assert response.status_code == 202, response.json()
    return response.json()["round_id"]


def test_a_round_the_app_started_is_worked(monkeypatch):
    started = []
    monkeypatch.setattr(improver, "start_round", started.append)
    round_id = start_a_round()
    assert send({"operation": "work_round", "round_id": round_id}) == {"accepted": True}
    assert started == [round_id]


def test_a_round_whose_work_fails_is_stopped(monkeypatch):
    def broken(round_id: str) -> None:
        raise RuntimeError("The improver broke")

    monkeypatch.setattr(improver, "start_round", broken)
    round_id = start_a_round()
    send({"operation": "work_round", "round_id": round_id})
    round_ = improver_api.get_round(round_id)
    assert round_["stage"] == "stopped"
    assert round_["stop_reason"] == "RuntimeError: The improver broke"


def test_a_round_is_carried_on_only_with_a_review(monkeypatch):
    monkeypatch.setattr(improver, "start_round", lambda round_id: None)
    round_id = start_a_round()
    payload = {"operation": "carry_round_on", "round_id": round_id, "proposal_id": 1}
    assert send(payload) == {"refused": "Proposal 1 has no review to carry on with"}


@pytest.mark.parametrize(
    ("payload", "wrong"),
    [
        ({"operation": "work_run"}, "run_id"),
        ({"operation": "work_run", "run_id": "RUN-1", "extra": 1}, "extra"),
        ({"operation": "make_tea"}, "make_tea"),
        ({"claim_id": "CLM-1001"}, "operation"),
    ],
)
def test_a_payload_that_is_wrong_says_what_is_wrong(calls, payload, wrong):
    with pytest.raises(ValueError, match=wrong):
        send(payload)
    assert calls == []


def test_getting_ready_without_the_key_fails_and_tries_again(monkeypatch):
    monkeypatch.delenv("UNDERCOVER_API_KEY")
    with pytest.raises(RuntimeError, match="UNDERCOVER_API_KEY"):
        send({"operation": "health"})
    monkeypatch.setenv("UNDERCOVER_API_KEY", API_KEY)
    assert send({"operation": "health"}) == {"healthy": True}


def test_secrets_are_fetched_from_their_scope_once(monkeypatch):
    fetched = []

    def get_secret(*, scope: str, key: str):
        fetched.append((scope, key))
        return SimpleNamespace(value=base64.b64encode(b"the key").decode())

    client = SimpleNamespace(secrets=SimpleNamespace(get_secret=get_secret))
    monkeypatch.setattr(workspace, "client", lambda: client)
    monkeypatch.setenv("DATABRICKS_SECRET_UNDERCOVER_API_KEY", "undercover/api-key")
    monkeypatch.setenv("UNDERCOVER_API_KEY", "")  # restored after the test
    send({"operation": "health"})
    send({"operation": "health"})
    assert fetched == [("undercover", "api-key")]
    assert os.environ["UNDERCOVER_API_KEY"] == "the key"


def test_a_secret_already_set_by_the_laptops_env_isnt_fetched(monkeypatch):
    monkeypatch.setenv("DATABRICKS_SECRET_UNDERCOVER_API_KEY", "undercover/api-key")
    assert send({"operation": "health"}) == {"healthy": True}  # no workspace call


def invocations() -> TestClient:
    app = FastAPI()
    app.middleware("http")(agentbricks.require_key)

    @app.post("/api/invocations")
    def invoked() -> dict:
        return {"ok": True}

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    return TestClient(app)


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}])
def test_an_invocation_needs_the_agents_key(headers):
    response = invocations().post("/api/invocations", headers=headers)
    assert response.status_code == 401
    assert response.json() == {"detail": "The agent's key is missing or wrong"}


def test_an_invocation_with_the_key_goes_through():
    response = invocations().post("/api/invocations", headers={"X-API-Key": API_KEY})
    assert response.json() == {"ok": True}


def test_the_key_is_fetched_from_its_scope_before_the_first_check(monkeypatch):
    """Deployed, the key is only in the scope until something fetches it."""
    fetched = []

    def get_secret(*, scope: str, key: str):
        fetched.append((scope, key))
        return SimpleNamespace(value=base64.b64encode(API_KEY.encode()).decode())

    client = SimpleNamespace(secrets=SimpleNamespace(get_secret=get_secret))
    monkeypatch.setattr(workspace, "client", lambda: client)
    monkeypatch.setenv("DATABRICKS_SECRET_UNDERCOVER_API_KEY", "undercover/api-key")
    monkeypatch.setenv("UNDERCOVER_API_KEY", "")  # restored after the test
    app = invocations()
    for _ in range(2):
        response = app.post("/api/invocations", headers={"X-API-Key": API_KEY})
        assert response.json() == {"ok": True}
    assert fetched == [("undercover", "api-key")]


def test_without_a_key_of_its_own_every_invocation_is_refused(monkeypatch):
    """An empty key never matches a request that sends none."""
    monkeypatch.setenv("UNDERCOVER_API_KEY", "")
    assert invocations().post("/api/invocations").status_code == 401


def test_other_routes_need_no_key():
    assert invocations().get("/health").json() == {"ok": True}


def test_importing_the_agent_opens_nothing_and_fetches_nothing():
    code = (
        "import os\n"
        "os.environ['DATABRICKS_SECRET_UNDERCOVER_API_KEY'] = 'undercover/api-key'\n"
        "os.environ.pop('UNDERCOVER_API_KEY', None)\n"
        "from agent import checkpoints, readiness\n"
        "import agent.agentbricks\n"
        "assert checkpoints.lakebase_pool.cache_info().currsize == 0\n"
        "assert checkpoints.in_memory.cache_info().currsize == 0\n"
        "assert readiness.get_ready.cache_info().currsize == 0\n"
        "assert 'UNDERCOVER_API_KEY' not in os.environ\n"
    )
    done = subprocess.run(  # noqa: S603  our own interpreter, our own code
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
