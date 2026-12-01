import json

import httpx
import pytest
from backend import agent_runtime, copilot_service
from botocore.exceptions import ClientError

REAL_START = copilot_service.start  # the tests' fixture swaps in a stand-in
CONVERSATION = "3f2b6c1e-8d4a-4b7e-9c1f-0a2b3c4d5e6f"
ARN = "arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/undercover_copilot-x"


@pytest.fixture(autouse=True)
def the_real_start(monkeypatch):
    monkeypatch.setattr(copilot_service, "start", REAL_START)
    monkeypatch.setattr(copilot_service, "BUSY_WAIT", 0)


def conflict() -> ClientError:
    return ClientError({"Error": {"Code": "ConflictException"}}, "InvokeAgentRuntime")


class Runtime:
    """A stand-in for boto3's bedrock-agentcore client."""

    def __init__(self, answers: list) -> None:
        self.answers = answers
        self.calls: list[dict] = []

    def client(self, service: str, **kwargs):
        return self

    def invoke_agent_runtime(self, **kwargs) -> dict:
        self.calls.append(kwargs)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        body = json.dumps(answer).encode()
        return {"response": type("Body", (), {"read": lambda self: body})()}


def on_runtime(monkeypatch, *answers) -> Runtime:
    stand_in = Runtime(list(answers))
    monkeypatch.setattr(agent_runtime.boto3, "client", stand_in.client)
    monkeypatch.setenv("UNDERCOVER_COPILOT_RUNTIME", ARN)
    return stand_in


def test_on_the_laptop_a_turn_goes_to_8081_with_no_key(monkeypatch):
    posted = []

    def post(url: str, **kwargs) -> httpx.Response:
        posted.append({"url": url, **kwargs})
        return httpx.Response(200, json={"accepted": True})

    monkeypatch.setattr(agent_runtime.httpx, "post", post)
    monkeypatch.delenv("UNDERCOVER_COPILOT", raising=False)
    copilot_service.take_turn(CONVERSATION, "T-1", "the-sign-in")
    [request] = posted
    assert request["url"] == "http://127.0.0.1:8081/invocations"
    assert request["headers"] == {}
    assert request["json"] == {
        "operation": "turn",
        "conversation_id": CONVERSATION,
        "turn_id": "T-1",
        "sign_in": "the-sign-in",
    }


def test_on_runtime_the_conversation_is_the_session(monkeypatch):
    runtime = on_runtime(monkeypatch, {"accepted": True})
    copilot_service.answer(CONVERSATION, "T-1", "cancel", "the-sign-in")
    [call] = runtime.calls
    assert call["runtimeSessionId"] == CONVERSATION
    assert json.loads(call["payload"])["answer"] == "cancel"


def test_a_session_starting_or_stopping_is_tried_again(monkeypatch):
    runtime = on_runtime(monkeypatch, conflict(), conflict(), {"accepted": True})
    copilot_service.take_turn(CONVERSATION, "T-1", "s")
    assert len(runtime.calls) == 3


def test_a_session_still_busy_after_three_tries_wasnt_taken(monkeypatch):
    on_runtime(monkeypatch, conflict(), conflict(), conflict())
    with pytest.raises(agent_runtime.AgentNotTaken):
        copilot_service.take_turn(CONVERSATION, "T-1", "s")


def test_a_refusal_is_passed_on(monkeypatch):
    on_runtime(monkeypatch, {"refused": "That turn isn't working"})
    with pytest.raises(agent_runtime.AgentRefused, match="isn't working"):
        copilot_service.take_turn(CONVERSATION, "T-1", "s")


def test_any_other_error_answer_isnt_retried(monkeypatch):
    denied = ClientError({"Error": {"Code": "AccessDeniedException"}}, "Invoke")
    runtime = on_runtime(monkeypatch, denied)
    with pytest.raises(agent_runtime.AgentNotTaken):
        copilot_service.take_turn(CONVERSATION, "T-1", "s")
    assert len(runtime.calls) == 1
