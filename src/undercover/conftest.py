import pytest

from backend import agent_service, auth, copilot_service, judge, seed
from backend.db import engine
from backend.tests.judge_stub import StubJudge
from backend.tests.signin import API_KEY, PUBLIC_KEY


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Give every test its own freshly seeded SQLite database, never Supabase."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "undercover.db"))
    seed.create(engine())


@pytest.fixture(autouse=True)
def test_signing_key(monkeypatch):
    """Check sign-ins against the tests' own key, never Supabase's."""
    monkeypatch.setattr(auth, "signing_key", lambda token: PUBLIC_KEY)


@pytest.fixture(autouse=True)
def stub_judge(monkeypatch) -> StubJudge:
    """Grade with a stub judge, never OpenRouter's."""
    monkeypatch.delenv("MODEL_NAME", raising=False)
    stand_in = StubJudge()
    monkeypatch.setattr(judge, "decide", stand_in.decide)
    return stand_in


@pytest.fixture(autouse=True)
def agent_calls(monkeypatch) -> list[dict]:
    """Take what the backend hands the agent, which tests never reach, and never
    send it to AgentCore Runtime. The agent takes every piece of work."""
    monkeypatch.delenv("UNDERCOVER_AGENT_RUNTIME", raising=False)
    calls: list[dict] = []

    def take(payload: dict) -> dict:
        calls.append(payload)
        return {"accepted": True}

    monkeypatch.setattr(agent_service, "invoke", take)
    return calls


@pytest.fixture(autouse=True)
def copilot_calls(monkeypatch) -> list[tuple[dict, str]]:
    """Take what the backend hands the Copilot, which tests never reach, and never
    send it to AgentCore Runtime. The Copilot takes every turn."""
    monkeypatch.delenv("UNDERCOVER_COPILOT_RUNTIME", raising=False)
    calls: list[tuple[dict, str]] = []

    def take(payload: dict, conversation_id: str) -> None:
        calls.append((payload, conversation_id))

    monkeypatch.setattr(copilot_service, "start", take)
    return calls


@pytest.fixture(autouse=True)
def agent_api_key(monkeypatch):
    """Give the backend and the agent the tests' own API key."""
    monkeypatch.setenv("UNDERCOVER_API_KEY", API_KEY)
