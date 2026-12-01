import subprocess
import sys
import time
from threading import Event

import pytest
from agent import readiness
from agent.copilot import entrypoint, turns
from backend.main import app as backend
from backend.tests.signin import DANA, token
from fastapi.testclient import TestClient
from starlette.testclient import TestClient as CopilotClient

DANA_TOKEN = token(DANA)
copilot = CopilotClient(entrypoint.app)  # no key: the sign-in rides in each payload
dana = TestClient(backend, headers={"Authorization": f"Bearer {DANA_TOKEN}"})


@pytest.fixture(autouse=True)
def not_ready_yet():
    entrypoint.get_ready.cache_clear()
    yield
    settle()
    entrypoint.get_ready.cache_clear()


def ping() -> str:
    return copilot.get("/ping").json()["status"]


def settle() -> None:
    deadline = time.monotonic() + 10
    while ping() != "Healthy":
        assert time.monotonic() < deadline, "the turn never ended"
        time.sleep(0.01)


def send(payload: dict):
    return copilot.post("/invocations", json=payload)


def a_turn() -> dict:
    conversation = dana.post("/api/conversations", json={"message": "Hi"}).json()
    return {
        "operation": "turn",
        "conversation_id": conversation["conversation_id"],
        "turn_id": conversation["turns"][0]["turn_id"],
        "sign_in": DANA_TOKEN,
    }


def test_the_health_check_answers_without_any_key():
    assert send({"operation": "health"}).json() == {"healthy": True}


def test_a_turn_is_taken_and_the_ping_is_busy_until_it_ends(monkeypatch):
    release = Event()
    taken = []

    def take_turn(*args) -> None:
        taken.append(args)
        release.wait(5)

    monkeypatch.setattr(turns, "take_turn", take_turn)
    payload = a_turn()
    assert send(payload).json() == {"accepted": True}
    assert ping() == "HealthyBusy"
    release.set()
    settle()
    assert taken == [(payload["conversation_id"], payload["turn_id"], DANA_TOKEN)]


def test_an_answer_to_a_confirmation_is_taken(monkeypatch):
    answered = []
    monkeypatch.setattr(turns, "answer", lambda *args: answered.append(args))
    payload = {**a_turn(), "operation": "answer", "answer": "cancel"}
    assert send(payload).json() == {"accepted": True}
    settle()
    assert answered == [
        (payload["conversation_id"], payload["turn_id"], "cancel", DANA_TOKEN)
    ]


def test_a_turn_that_isnt_working_is_refused(monkeypatch):
    payload = a_turn()
    dana.post(
        f"/api/conversations/{payload['conversation_id']}/turns/"
        f"{payload['turn_id']}/finish",
        json={"answer": "Done."},
    )
    answer = send(payload).json()
    assert answer == {"refused": f"Turn {payload['turn_id']} isn't working"}


def test_a_payload_that_is_wrong_says_what_without_repeating_the_sign_in():
    response = send({"operation": "turn", "turn_id": "T", "sign_in": DANA_TOKEN})
    assert response.status_code == 400
    assert "conversation_id" in response.json()["error"]
    assert DANA_TOKEN not in response.text


def test_on_runtime_every_credential_but_the_agents_key_is_fetched_once(monkeypatch):
    fetched = []
    monkeypatch.setattr(
        readiness, "fetch", lambda setting, provider: fetched.append(setting)
    )
    for name in ("GROQ_API_KEY", "DATABASE_URL", "UNDERCOVER_API_KEY"):
        monkeypatch.setenv(f"AGENTCORE_CREDENTIAL_{name}_NAME", name.lower())
    send({"operation": "health"})
    send({"operation": "health"})
    assert sorted(fetched) == ["DATABASE_URL", "GROQ_API_KEY"]


def test_importing_the_copilot_opens_nothing():
    code = (
        "from agent import checkpoints\n"
        "from agent.copilot import entrypoint, turns\n"
        "assert checkpoints.pool.cache_info().currsize == 0\n"
        "assert checkpoints.in_memory.cache_info().currsize == 0\n"
        "assert turns.instructions.cache_info().currsize == 0\n"
    )
    done = subprocess.run(  # noqa: S603  our own interpreter, our own code
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
