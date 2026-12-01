import subprocess
import sys
import time
from threading import Event

import pytest
from agent import dispatcher, entrypoint, harness, improver, improver_api, readiness
from agent import heartbeat as operations_heartbeat
from backend.main import app as backend
from backend.tests import runs_helpers
from backend.tests.signin import API_KEY, as_both, as_handler
from fastapi.testclient import TestClient
from starlette.testclient import TestClient as AgentClient

KEY = {"Authorization": f"Bearer {API_KEY}"}
agent = AgentClient(entrypoint.app, headers=KEY)
db = TestClient(backend, headers=as_both())


@pytest.fixture(autouse=True)
def not_ready_yet():
    """Each test's agent starts as a fresh process does, not yet ready."""
    readiness.get_ready.cache_clear()
    yield
    settle()
    readiness.get_ready.cache_clear()


def settle() -> None:
    """Wait until the work the agent took has ended, as its ping says."""
    deadline = time.monotonic() + 10
    while ping() != "Healthy":
        assert time.monotonic() < deadline, "the work never ended"
        time.sleep(0.01)


def ping() -> str:
    return agent.get("/ping").json()["status"]


def send(payload: dict, client: AgentClient = agent):
    return client.post("/invocations", json=payload)


@pytest.fixture
def calls(monkeypatch) -> list[tuple]:
    made: list[tuple] = []
    monkeypatch.setattr(harness, "run_claim", lambda *args: made.append(("run", *args)))
    monkeypatch.setattr(
        dispatcher, "dispatch", lambda *args: made.append(("dispatch", *args))
    )
    return made


def latest() -> dict:
    return db.get("/api/dispatches/latest").json()


def test_the_health_check_answers_without_the_key():
    response = send({"operation": "health"}, AgentClient(entrypoint.app))
    assert response.status_code == 200
    assert response.json() == {"healthy": True}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
def test_off_runtime_work_needs_the_key(calls, headers):
    response = send(
        {"operation": "run_claim", "claim_id": "CLM-1001"},
        AgentClient(entrypoint.app, headers=headers),
    )
    assert response.status_code == 401
    assert response.json() == {"error": "The agent's key is missing or wrong"}
    assert calls == []


def test_on_runtime_no_key_is_asked_for(calls, monkeypatch):
    monkeypatch.setattr(readiness, "fetch", lambda setting, provider: None)
    monkeypatch.setenv("AGENTCORE_CREDENTIAL_GROQ_API_KEY_NAME", "groq")
    response = send(
        {"operation": "run_claim", "claim_id": "CLM-1001"},
        AgentClient(entrypoint.app),
    )
    assert response.json() == {"accepted": True}


def test_running_a_claim(calls):
    assert send({"operation": "run_claim", "claim_id": "CLM-1001"}).json() == {
        "accepted": True
    }
    settle()
    assert calls[0][:2] == ("run", "CLM-1001")
    assert calls[0][2]


def test_resuming_a_paused_claim(monkeypatch):
    resumed = []
    monkeypatch.setattr(harness, "take_paused", lambda claim_id: (claim_id, "worker"))
    monkeypatch.setattr(harness, "resume", lambda *args: resumed.append(args))
    payload = {"operation": "resume_claim", "claim_id": "CLM-1001"}
    assert send(payload).json() == {"accepted": True}
    settle()
    assert resumed == [("CLM-1001", "worker")]


def test_a_claim_that_isnt_paused_is_refused(calls):
    payload = {"operation": "resume_claim", "claim_id": "CLM-1001"}
    assert send(payload).json() == {
        "refused": "CLM-1001 has no handler's answer to resume with"
    }
    assert calls == []


def test_a_run_the_app_created_is_worked_and_finished(calls):
    run = runs_helpers.new_dispatch(3)
    payload = {"operation": "work_run", "run_id": run["run_id"]}
    assert send(payload).json() == {"accepted": True}
    settle()
    assert calls == [("dispatch", run["run_id"], 3)]
    worked = db.get(f"/api/runs/{run['run_id']}").json()
    assert worked["status"] == "finished"
    assert (worked["model"], worked["reasoning_effort"]) == (
        "qwen/qwen3.8-27b",
        "default",
    )


def test_the_run_records_the_model_the_agent_works_with(calls, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "openai/gpt-oss-20b")
    run = runs_helpers.new_dispatch(1)
    send({"operation": "work_run", "run_id": run["run_id"]})
    settle()
    worked = db.get(f"/api/runs/{run['run_id']}").json()
    assert (worked["model"], worked["reasoning_effort"]) == (
        "openai/gpt-oss-20b",
        "default",
    )


def test_a_run_that_isnt_running_is_refused(calls):
    run = runs_helpers.new_dispatch(1)
    runs_helpers.finish(run["run_id"])
    payload = {"operation": "work_run", "run_id": run["run_id"]}
    assert send(payload).json() == {"refused": f"Run {run['run_id']} is finished"}
    assert calls == []


def test_a_failed_run_stops_only_itself(monkeypatch):
    def broken(run_id: str, agents: int) -> None:
        raise RuntimeError("The backend went away")

    monkeypatch.setattr(dispatcher, "dispatch", broken)
    monkeypatch.setattr(improver, "start_round", lambda round_id: None)
    round_id = start_a_round()
    change = {"instructions": "x", "model": "qwen/qwen3.8-27b"}
    change |= {"reasoning_effort": "default", "reason": "r"}
    db.post(f"/api/rounds/{round_id}/changes", json=change)  # the round waits
    run = runs_helpers.new_dispatch(2)
    send({"operation": "work_run", "run_id": run["run_id"]})
    settle()
    failed = db.get(f"/api/runs/{run['run_id']}").json()
    assert failed["status"] == "failed"
    assert failed["error"] == "RuntimeError: The backend went away"
    assert improver_api.get_round(round_id)["stage"] == "awaiting_change"


def start_a_round() -> str:
    response = db.post("/api/rounds/start", headers=as_handler())
    assert response.status_code == 202, response.json()
    return response.json()["round_id"]


def test_a_round_the_app_started_is_worked(monkeypatch):
    started = []
    monkeypatch.setattr(improver, "start_round", started.append)
    round_id = start_a_round()
    assert send({"operation": "work_round", "round_id": round_id}).json() == {
        "accepted": True
    }
    settle()
    assert started == [round_id]


def test_a_round_that_isnt_open_is_refused(monkeypatch):
    monkeypatch.setattr(improver, "start_round", lambda round_id: None)
    round_id = start_a_round()
    db.post(f"/api/rounds/{round_id}/stop", headers=as_handler())
    response = send({"operation": "work_round", "round_id": round_id})
    assert response.json() == {"refused": "Round 1 is stopped"}


def test_a_round_whose_work_fails_is_stopped_with_its_evaluation(monkeypatch):
    def broken(round_id: str) -> None:
        raise RuntimeError("The improver broke")

    monkeypatch.setattr(improver, "start_round", broken)
    round_id = start_a_round()
    send({"operation": "work_round", "round_id": round_id})
    settle()
    round_ = improver_api.get_round(round_id)
    assert round_["stage"] == "stopped"
    assert round_["stop_reason"] == "RuntimeError: The improver broke"


def test_a_round_is_carried_on_only_with_a_review(monkeypatch):
    carried = []
    monkeypatch.setattr(improver, "carry_on", lambda *args: carried.append(args))
    round_id = start_a_round()
    payload = {"operation": "carry_round_on", "round_id": round_id, "proposal_id": 1}
    assert send(payload).json() == {
        "refused": "Proposal 1 has no review to carry on with"
    }
    assert carried == []


def test_a_resume_runs_beside_a_dispatch(monkeypatch):
    resumed = []
    monkeypatch.setattr(harness, "take_paused", lambda claim_id: (claim_id, "worker"))
    monkeypatch.setattr(harness, "resume", lambda *args: resumed.append(args))
    runs_helpers.new_dispatch(1)
    payload = {"operation": "resume_claim", "claim_id": "CLM-1001"}
    assert send(payload).json() == {"accepted": True}
    settle()
    assert resumed == [("CLM-1001", "worker")]


def test_the_heartbeat_tells_the_app_while_a_run_is_worked(monkeypatch):
    monkeypatch.setattr(operations_heartbeat, "EVERY", 0.01)
    release = Event()
    monkeypatch.setattr(dispatcher, "dispatch", lambda *args: release.wait(5))
    run = runs_helpers.new_dispatch(1)
    send({"operation": "work_run", "run_id": run["run_id"]})
    deadline = time.monotonic() + 5
    while db.get(f"/api/runs/{run['run_id']}").json()["heard_at"] is None:
        assert time.monotonic() < deadline, "the agent never spoke"
        time.sleep(0.01)
    release.set()


@pytest.mark.parametrize(
    ("payload", "wrong"),
    [
        ({"operation": "work_run"}, "run_id"),
        ({"operation": "carry_round_on", "round_id": "ROUND-1"}, "proposal_id"),
        ({"operation": "work_run", "run_id": "RUN-1", "extra": 1}, "extra"),
        ({"operation": "make_tea"}, "make_tea"),
        ({"claim_id": "CLM-1001"}, "operation"),
    ],
)
def test_a_payload_that_is_wrong_says_what_is_wrong(calls, payload, wrong):
    response = send(payload)
    assert response.status_code == 400
    assert wrong in response.json()["error"]
    assert calls == []


def test_the_ping_is_busy_while_work_goes_on_and_healthy_after(monkeypatch):
    release = Event()
    monkeypatch.setattr(harness, "run_claim", lambda *args: release.wait(5))
    send({"operation": "run_claim", "claim_id": "CLM-1001"})
    assert ping() == "HealthyBusy"
    release.set()
    settle()
    assert ping() == "Healthy"


def test_the_ping_is_healthy_after_work_that_failed(monkeypatch):
    def broken(*args) -> None:
        raise RuntimeError("The work failed")

    monkeypatch.setattr(harness, "run_claim", broken)
    send({"operation": "run_claim", "claim_id": "CLM-1001"})
    settle()
    assert ping() == "Healthy"


def test_getting_ready_happens_once(monkeypatch):
    stopped = []
    monkeypatch.setattr(readiness.random, "seed", lambda: stopped.append(1))
    send({"operation": "health"})
    send({"operation": "health"})
    assert stopped == [1]


def test_on_runtime_the_first_request_fetches_each_credential_once(monkeypatch):
    fetched = []

    def requires_api_key(*, provider_name: str):
        def decorator(func):
            def wrapper():
                fetched.append(provider_name)
                return func(api_key=f"value from {provider_name}")

            return wrapper

        return decorator

    monkeypatch.setattr(readiness, "requires_api_key", requires_api_key)
    monkeypatch.setenv("AGENTCORE_CREDENTIAL_GROQ_API_KEY_NAME", "groq-provider")
    monkeypatch.setenv("AGENTCORE_CREDENTIAL_OPENROUTER_API_KEY_NAME", "or-provider")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    assert send({"operation": "health"}).json() == {"healthy": True}
    send({"operation": "health"})
    assert sorted(fetched) == ["groq-provider", "or-provider"]
    assert readiness.os.environ["GROQ_API_KEY"] == "value from groq-provider"
    assert readiness.os.environ["OPENROUTER_API_KEY"] == "value from or-provider"


def test_getting_ready_that_fails_answers_with_the_error_and_tries_again(monkeypatch):
    monkeypatch.delenv("UNDERCOVER_API_KEY")
    response = send({"operation": "health"})
    assert response.status_code == 500
    assert response.json() == {
        "error": "UNDERCOVER_API_KEY is missing from the environment"
    }
    monkeypatch.setenv("UNDERCOVER_API_KEY", API_KEY)
    assert send({"operation": "health"}).json() == {"healthy": True}


def test_importing_the_agent_opens_nothing_and_fetches_nothing():
    code = (
        "import os\n"
        "os.environ['AGENTCORE_CREDENTIAL_GROQ_API_KEY_NAME'] = 'groq'\n"
        "os.environ.pop('GROQ_API_KEY', None)\n"
        "from agent import checkpoints, readiness\n"
        "import agent.entrypoint\n"
        "assert checkpoints.pool.cache_info().currsize == 0\n"
        "assert checkpoints.in_memory.cache_info().currsize == 0\n"
        "assert readiness.get_ready.cache_info().currsize == 0\n"
        "assert 'GROQ_API_KEY' not in os.environ\n"
    )
    done = subprocess.run(  # noqa: S603  our own interpreter, our own code
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
