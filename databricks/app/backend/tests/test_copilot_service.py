import httpx
import pytest

from backend import agent_runtime, copilot_service
from backend.tests.test_agent_runtime import Posted, completed

REAL_START = copilot_service.start  # the tests' fixture swaps in a stand-in
CONVERSATION = "3f2b6c1e-8d4a-4b7e-9c1f-0a2b3c4d5e6f"
COPILOT = "https://agent-bricks-uc-copilot-1.aws.databricksapps.com"


@pytest.fixture
def posted(monkeypatch) -> Posted:
    monkeypatch.setattr(copilot_service, "start", REAL_START)
    stand_in = Posted()
    monkeypatch.setattr(agent_runtime.httpx, "post", stand_in)
    return stand_in


def test_a_turn_goes_in_the_conversations_session_with_no_key(posted, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_COPILOT", COPILOT)
    copilot_service.take_turn(CONVERSATION, "TURN-1", "the-hand-over")
    [request] = posted.requests
    assert request["url"] == f"{COPILOT}/api/invocations"
    assert request["json"]["session_id"] == CONVERSATION
    assert request["json"]["input"] == {
        "operation": "turn",
        "conversation_id": CONVERSATION,
        "turn_id": "TURN-1",
        "sign_in": "the-hand-over",
    }
    assert "X-API-Key" not in request["headers"]


def test_on_the_laptop_the_copilot_is_on_8081(posted, monkeypatch):
    monkeypatch.delenv("UNDERCOVER_COPILOT", raising=False)
    copilot_service.answer(CONVERSATION, "TURN-1", "cancel", "the-hand-over")
    [request] = posted.requests
    assert request["url"] == "http://127.0.0.1:8081/api/invocations"
    assert request["json"]["input"]["answer"] == "cancel"


def test_a_refusal_is_passed_on(posted):
    posted.answer = completed({"refused": "Turn TURN-1 isn't working"})
    with pytest.raises(agent_runtime.AgentRefused, match="isn't working"):
        copilot_service.take_turn(CONVERSATION, "TURN-1", "the-hand-over")


def test_an_error_answer_isnt_taken(posted):
    posted.answer = httpx.Response(503, text="Starting")
    with pytest.raises(agent_runtime.AgentNotTaken):
        copilot_service.take_turn(CONVERSATION, "TURN-1", "the-hand-over")
