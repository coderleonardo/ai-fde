import base64
import subprocess
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agent.copilot import agentbricks, turns
from backend.main import app as backend
from backend.tests.signin import DANA, as_handler, token
from on_databricks import workspace

DANA_TOKEN = token(DANA)
dana = TestClient(backend, headers=as_handler(DANA))


@pytest.fixture(autouse=True)
def not_ready_yet():
    agentbricks.get_ready.cache_clear()
    yield
    agentbricks.get_ready.cache_clear()


@pytest.fixture(autouse=True)
def inline(monkeypatch) -> list[str]:
    """Run the work the Copilot takes at once, in the test, and note its name."""
    started: list[str] = []

    def run(name: str, work) -> None:
        started.append(name)
        work()

    monkeypatch.setattr(agentbricks, "in_background", run)
    return started


def a_turn() -> dict:
    conversation = dana.post("/api/conversations", json={"message": "Hi"}).json()
    return {
        "operation": "turn",
        "conversation_id": conversation["conversation_id"],
        "turn_id": conversation["turns"][0]["turn_id"],
        "sign_in": DANA_TOKEN,
    }


def test_the_health_check_answers_healthy():
    assert agentbricks.answer({"operation": "health"}) == {"healthy": True}


def test_a_turn_is_taken_in_the_background(monkeypatch, inline):
    taken = []
    monkeypatch.setattr(turns, "take_turn", lambda *args: taken.append(args))
    payload = a_turn()
    assert agentbricks.answer(payload) == {"accepted": True}
    assert inline == ["turn"]
    assert taken == [(payload["conversation_id"], payload["turn_id"], DANA_TOKEN)]


def test_an_answer_to_a_confirmation_is_taken(monkeypatch):
    answered = []
    monkeypatch.setattr(turns, "answer", lambda *args: answered.append(args))
    payload = {**a_turn(), "operation": "answer", "answer": "cancel"}
    assert agentbricks.answer(payload) == {"accepted": True}
    assert answered == [
        (payload["conversation_id"], payload["turn_id"], "cancel", DANA_TOKEN)
    ]


def test_a_turn_that_isnt_working_is_refused():
    payload = a_turn()
    dana.post(
        f"/api/conversations/{payload['conversation_id']}/turns/"
        f"{payload['turn_id']}/finish",
        json={"answer": "Done."},
    )
    assert agentbricks.answer(payload) == {
        "refused": f"Turn {payload['turn_id']} isn't working"
    }


def test_a_bad_hand_over_is_refused_by_the_app():
    payload = {**a_turn(), "sign_in": "not-a-hand-over"}
    refused = agentbricks.answer(payload)["refused"]
    assert "sign-in isn't valid" in refused


def test_a_payload_that_is_wrong_says_what_without_repeating_the_hand_over():
    with pytest.raises(ValueError, match="conversation_id") as wrong:
        agentbricks.answer({"operation": "turn", "turn_id": "T", "sign_in": DANA_TOKEN})
    assert DANA_TOKEN not in str(wrong.value)


def test_every_secret_but_the_agents_key_is_fetched_once(monkeypatch):
    fetched = []

    def get_secret(*, scope: str, key: str):
        fetched.append(key)
        return SimpleNamespace(value=base64.b64encode(b"a value").decode())

    client = SimpleNamespace(secrets=SimpleNamespace(get_secret=get_secret))
    monkeypatch.setattr(workspace, "client", lambda: client)
    monkeypatch.setenv("DATABRICKS_SECRET_UNDERCOVER_API_KEY", "undercover/api-key")
    monkeypatch.setenv("DATABRICKS_SECRET_SOMETHING_ELSE", "undercover/else")
    monkeypatch.setenv("UNDERCOVER_API_KEY", "")
    monkeypatch.setenv("SOMETHING_ELSE", "")  # restored after the test
    agentbricks.answer({"operation": "health"})
    agentbricks.answer({"operation": "health"})
    assert fetched == ["else"]


def test_importing_the_copilot_opens_nothing():
    code = (
        "from agent import checkpoints\n"
        "from agent.copilot import agentbricks, turns\n"
        "assert checkpoints.lakebase_pool.cache_info().currsize == 0\n"
        "assert checkpoints.in_memory.cache_info().currsize == 0\n"
        "assert turns.instructions.cache_info().currsize == 0\n"
    )
    done = subprocess.run(  # noqa: S603  our own interpreter, our own code
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
