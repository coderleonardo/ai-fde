import subprocess
import sys
import time
from threading import Event

import pytest
from agent import api, dispatcher, entrypoint, harness, improver, operations, readiness
from backend.main import app as backend
from backend.tests.signin import API_KEY, as_both
from fastapi.testclient import TestClient
from starlette.testclient import TestClient as AgentClient

KEY = {"Authorization": f"Bearer {API_KEY}"}
agent = AgentClient(entrypoint.app, headers=KEY)
db = TestClient(backend, headers=as_both())
SETTINGS = {
    "config_version": 1,
    "model": "qwen/qwen3.8-27b",
    "reasoning_effort": "default",
}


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


def test_a_dispatch_is_created_through_the_backend_and_worked(calls):
    assert send({"operation": "start_dispatch", "agents": 3}).json() == {
        "accepted": True
    }
    settle()
    run = latest()
    assert calls == [("dispatch", run["run_id"], 3)]
    assert run["kind"] == "dispatch"
    assert run["concurrency"] == 3
    assert run["config_version"] == 1
    assert run["status"] == "finished"
    assert not operations.run_lock.locked()


def test_an_evaluation_is_created_with_its_set_and_worked(calls):
    payload = {
        "operation": "start_evaluation",
        "agents": 5,
        "eval_set": "held_out",
        "tiny": True,
    }
    assert send(payload).json() == {"accepted": True}
    settle()
    (_, run_id, agents) = calls[0]
    run = db.get(f"/api/runs/{run_id}").json()
    assert agents == 5
    assert (run["kind"], run["eval_set"], run["tiny"]) == (
        "evaluation",
        "held_out",
        True,
    )
    assert len(run["claims"]) == 5


@pytest.mark.parametrize(
    "payload",
    [
        {"operation": "start_dispatch", "agents": 3},
        {
            "operation": "start_evaluation",
            "agents": 3,
            "eval_set": "evaluation",
            "tiny": False,
        },
        {"operation": "start_round", "handler_id": "HND-01"},
    ],
)
def test_a_second_start_is_refused_while_a_run_is_going(calls, payload):
    operations.take_run_lock("something")
    try:
        response = send(payload)
    finally:
        operations.release_run_lock()
    assert response.json() == {"refused": "Not now: something is running"}
    assert calls == []


def test_a_round_is_started_for_the_handler_who_asked(monkeypatch):
    started = []
    monkeypatch.setattr(improver, "start_round", started.append)
    payload = {"operation": "start_round", "handler_id": "HND-01"}
    assert send(payload).json() == {"accepted": True}
    settle()
    assert started == ["HND-01"]
    assert not operations.run_lock.locked()


@pytest.mark.parametrize(
    ("payload", "wrong"),
    [
        ({"operation": "start_dispatch"}, "agents"),
        ({"operation": "start_dispatch", "agents": 26}, "agents"),
        ({"operation": "start_dispatch", "agents": 3, "extra": 1}, "extra"),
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


def test_a_dispatch_that_breaks_is_marked_failed(monkeypatch):
    def broken(run_id: str, agents: int) -> None:
        raise RuntimeError("The backend went away")

    monkeypatch.setattr(dispatcher, "dispatch", broken)
    send({"operation": "start_dispatch", "agents": 2})
    settle()
    run = latest()
    assert run["status"] == "failed"
    assert run["error"] == "RuntimeError: The backend went away"
    assert not operations.run_lock.locked()


def test_getting_ready_marks_runs_cut_off_by_a_restart_as_stopped():
    run = api.create_dispatch(3, SETTINGS)
    send({"operation": "health"})
    assert db.get(f"/api/runs/{run['run_id']}").json()["status"] == "stopped"


def test_getting_ready_happens_once(monkeypatch):
    stopped = []
    monkeypatch.setattr(api, "stop_runs", lambda: stopped.append(1))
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
