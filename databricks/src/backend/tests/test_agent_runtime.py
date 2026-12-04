import httpx
import pytest

from backend import agent_runtime, agent_service
from on_databricks import app_auth

PAYLOAD = {"operation": "work_run", "run_id": "RUN-1"}
AGENT = "https://agent-bricks-uc-agent-1.aws.databricksapps.com"


@pytest.fixture(autouse=True)
def the_real_routes(monkeypatch):
    """Reach the stand-in below through the app's own route."""
    monkeypatch.setattr(agent_service, "invoke", agent_runtime.invoke)


class Posted:
    """A stand-in for httpx.post: records each request and answers as Agent Bricks
    does, with the handler's output inside a completed invocation, or raises."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.answer: httpx.Response | Exception = completed({"accepted": True})

    def __call__(self, url: str, **kwargs) -> httpx.Response:
        self.requests.append({"url": url, **kwargs})
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def completed(output: dict) -> httpx.Response:
    return httpx.Response(200, json={"status": "completed", "output": output})


@pytest.fixture
def posted(monkeypatch) -> Posted:
    stand_in = Posted()
    monkeypatch.setattr(agent_runtime.httpx, "post", stand_in)
    monkeypatch.setattr(app_auth, "headers", lambda: {"Authorization": "Bearer sp"})
    return stand_in


def test_the_payload_goes_to_the_agents_invocations_with_both_credentials(
    posted, monkeypatch
):
    monkeypatch.setenv("UNDERCOVER_AGENT", AGENT)
    monkeypatch.setenv("UNDERCOVER_API_KEY", "the-key")
    agent_service.start(PAYLOAD)
    [request] = posted.requests
    assert request["url"] == f"{AGENT}/api/invocations"
    assert request["json"]["input"] == PAYLOAD
    assert request["json"]["id"] != request["json"]["session_id"]
    assert request["headers"] == {"Authorization": "Bearer sp", "X-API-Key": "the-key"}


def test_each_call_is_an_invocation_of_its_own(posted):
    agent_service.start(PAYLOAD)
    agent_service.start(PAYLOAD)
    first, second = (r["json"] for r in posted.requests)
    assert first["id"] != second["id"]
    assert first["session_id"] != second["session_id"]


def test_on_the_laptop_the_agent_is_on_8080(posted, monkeypatch):
    monkeypatch.delenv("UNDERCOVER_AGENT", raising=False)
    agent_service.start(PAYLOAD)
    assert posted.requests[0]["url"] == "http://127.0.0.1:8080/api/invocations"


def test_a_refusal_is_passed_on(posted):
    posted.answer = completed({"refused": "Run RUN-1 is finished"})
    with pytest.raises(agent_runtime.AgentRefused, match="RUN-1 is finished"):
        agent_service.start(PAYLOAD)


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ConnectError("refused"),
        httpx.ConnectTimeout("slow"),
        httpx.Response(401, json={"detail": "The agent's key is missing or wrong"}),
        httpx.Response(200, json={"status": "failed", "error": "ValueError: x"}),
    ],
)
def test_work_the_agent_never_got_isnt_taken(posted, answer):
    posted.answer = answer
    with pytest.raises(agent_runtime.AgentNotTaken):
        agent_service.start(PAYLOAD)


@pytest.mark.parametrize(
    "answer", [httpx.ReadTimeout("slow"), httpx.RemoteProtocolError("cut off")]
)
def test_work_that_may_have_got_there_is_unsure(posted, answer):
    posted.answer = answer
    with pytest.raises(agent_runtime.AgentMayHaveIt):
        agent_service.start(PAYLOAD)
