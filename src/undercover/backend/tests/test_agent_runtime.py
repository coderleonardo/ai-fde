import json

import httpx
import pytest
from backend import agent_runtime, agent_service
from botocore.exceptions import (
    ClientError,
    EndpointConnectionError,
    IncompleteReadError,
    ReadTimeoutError,
)

PAYLOAD = {"operation": "work_run", "run_id": "RUN-1"}
ARN = "arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/undercover_agent-x"


@pytest.fixture(autouse=True)
def the_real_routes(monkeypatch):
    """Reach the stand-ins below through the app's own two routes."""
    monkeypatch.setattr(agent_service, "invoke", agent_runtime.invoke)


class Posted:
    """A stand-in for httpx.post: records each request and answers, or raises."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.answer: httpx.Response | Exception = httpx.Response(
            200, json={"accepted": True}
        )

    def __call__(self, url: str, **kwargs) -> httpx.Response:
        self.requests.append({"url": url, **kwargs})
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def posted(monkeypatch) -> Posted:
    stand_in = Posted()
    monkeypatch.setattr(agent_runtime.httpx, "post", stand_in)
    return stand_in


class Body:
    def __init__(self, data: bytes | Exception) -> None:
        self.data = data

    def read(self) -> bytes:
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


class Runtime:
    """A stand-in for boto3's bedrock-agentcore client."""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.made_with: list[dict] = []
        self.answer: bytes | Exception = json.dumps({"accepted": True}).encode()
        self.raises: Exception | None = None

    def client(self, service: str, **kwargs):
        self.made_with.append({"service": service, **kwargs})
        return self

    def invoke_agent_runtime(self, **kwargs) -> dict:
        self.calls.append(kwargs)
        if self.raises:
            raise self.raises
        return {"response": Body(self.answer)}


@pytest.fixture
def runtime(monkeypatch) -> Runtime:
    stand_in = Runtime()
    monkeypatch.setattr(agent_runtime.boto3, "client", stand_in.client)
    monkeypatch.setenv("UNDERCOVER_AGENT_RUNTIME", ARN)
    return stand_in


def test_on_the_laptop_the_payload_goes_to_invocations_with_the_key(
    posted, monkeypatch
):
    monkeypatch.setenv("UNDERCOVER_API_KEY", "the-key")
    monkeypatch.delenv("UNDERCOVER_AGENT", raising=False)
    agent_service.work_run("RUN-1")
    [request] = posted.requests
    assert request["url"] == "http://127.0.0.1:8080/invocations"
    assert request["json"] == PAYLOAD
    assert request["headers"] == {"Authorization": "Bearer the-key"}
    assert request["timeout"] == 10


def test_on_runtime_the_payload_goes_in_a_new_session_once(runtime, posted):
    agent_service.work_run("RUN-1")
    agent_service.work_run("RUN-1")
    first, second = runtime.calls
    assert first["agentRuntimeArn"] == ARN
    assert json.loads(first["payload"]) == PAYLOAD
    assert len(first["runtimeSessionId"]) >= 33
    assert first["runtimeSessionId"] != second["runtimeSessionId"]
    config = runtime.made_with[0]["config"]
    assert runtime.made_with[0]["service"] == "bedrock-agentcore"
    assert config.retries == {"total_max_attempts": 1}
    assert (config.connect_timeout, config.read_timeout) == (5, 20)
    assert posted.requests == []


def test_a_refusal_is_passed_on_from_the_laptop(posted):
    posted.answer = httpx.Response(200, json={"refused": "Not now"})
    with pytest.raises(agent_runtime.AgentRefused, match="Not now"):
        agent_service.work_run("RUN-1")


def test_a_refusal_is_passed_on_from_runtime(runtime):
    runtime.answer = json.dumps({"refused": "Not now"}).encode()
    with pytest.raises(agent_runtime.AgentRefused, match="Not now"):
        agent_service.work_run("RUN-1")


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ConnectError("Connection refused"),
        httpx.ConnectTimeout("Timed out connecting"),
        httpx.Response(401, json={"error": "The agent's key is missing or wrong"}),
        httpx.Response(500, json={"error": "It broke"}),
    ],
)
def test_on_the_laptop_work_the_agent_never_got_isnt_taken(posted, answer):
    posted.answer = answer
    with pytest.raises(agent_runtime.AgentNotTaken):
        agent_service.work_run("RUN-1")


@pytest.mark.parametrize(
    "answer",
    [httpx.ReadTimeout("Timed out reading"), httpx.RemoteProtocolError("Cut off")],
)
def test_on_the_laptop_work_that_may_have_got_there_is_unsure(posted, answer):
    posted.answer = answer
    with pytest.raises(agent_runtime.AgentMayHaveIt):
        agent_service.work_run("RUN-1")


@pytest.mark.parametrize(
    "error",
    [
        EndpointConnectionError(endpoint_url="https://bedrock-agentcore"),
        ClientError({"Error": {"Code": "AccessDeniedException"}}, "InvokeAgentRuntime"),
    ],
)
def test_on_runtime_work_the_agent_never_got_isnt_taken(runtime, error):
    runtime.raises = error
    with pytest.raises(agent_runtime.AgentNotTaken):
        agent_service.work_run("RUN-1")


def test_on_runtime_a_timeout_may_have_got_there(runtime):
    runtime.raises = ReadTimeoutError(endpoint_url="https://bedrock-agentcore")
    with pytest.raises(agent_runtime.AgentMayHaveIt):
        agent_service.work_run("RUN-1")


def test_on_runtime_an_answer_cut_off_may_have_got_there(runtime):
    runtime.answer = IncompleteReadError(actual_bytes=3, expected_bytes=20)
    with pytest.raises(agent_runtime.AgentMayHaveIt):
        agent_service.work_run("RUN-1")
