"""The fixtures every test suite here shares, the app's and both agents': a fresh
SQLite database each, the tests' own keys, stand-ins for the judge and both agents,
and nothing that reaches Databricks."""

import pytest

from backend import agent_service, copilot_service, judge, seed
from backend.db import engine
from backend.tests.judge_stub import StubJudge
from backend.tests.signin import API_KEY, SIGN_IN_SECRET
from on_databricks import app_auth, workspace


def no_workspace():
    raise AssertionError("A test tried to reach the Databricks workspace")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """No call from one app to another carries a real token, and nothing asks the
    workspace for anything a test didn't stub."""
    monkeypatch.delenv("LAKEBASE_ENDPOINT", raising=False)
    monkeypatch.setattr(app_auth, "headers", dict)
    monkeypatch.setattr(workspace, "client", no_workspace)


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, offline, monkeypatch):
    """Give every test its own freshly seeded SQLite database, never Lakebase."""
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "undercover.db"))
    seed.create(engine())


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    """Give the backend and the agent the tests' own key and hand-over secret."""
    monkeypatch.setenv("UNDERCOVER_API_KEY", API_KEY)
    monkeypatch.setenv("UNDERCOVER_SIGN_IN_SECRET", SIGN_IN_SECRET)


@pytest.fixture(autouse=True)
def stub_judge(monkeypatch) -> StubJudge:
    """Grade with a stub judge, never a model."""
    monkeypatch.setenv("JUDGE_MODEL", "system.ai.the-judge")
    stand_in = StubJudge()
    monkeypatch.setattr(judge, "decide", stand_in.decide)
    return stand_in


@pytest.fixture(autouse=True)
def agent_calls(monkeypatch) -> list[dict]:
    """Take what the backend hands the agent, which tests never reach. The agent
    takes every piece of work."""
    calls: list[dict] = []

    def take(payload: dict) -> dict:
        calls.append(payload)
        return {"accepted": True}

    monkeypatch.setattr(agent_service, "invoke", take)
    return calls


@pytest.fixture(autouse=True)
def copilot_calls(monkeypatch) -> list[tuple[dict, str]]:
    """Take what the backend hands the Copilot, which tests never reach. The Copilot
    takes every turn."""
    calls: list[tuple[dict, str]] = []

    def take(payload: dict, conversation_id: str) -> None:
        calls.append((payload, conversation_id))

    monkeypatch.setattr(copilot_service, "start", take)
    return calls
