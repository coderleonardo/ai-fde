import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel

from agent import api, checkpoints, dispatcher, graph, harness, mcp_calls
from backend.main import app
from backend.tests.fixtures import *  # noqa: F403  the app's fixtures, as the agents' tests run it in-process
from tests import context_stub
from tests.stubs import StubCheck, check


@pytest.fixture(autouse=True)
def in_process_backend(monkeypatch):
    """Send the agent's backend calls to the backend in this process, and its calls
    to the context layer to the context layer's functions."""
    monkeypatch.setattr(api, "client", lambda: TestClient(app))
    monkeypatch.setattr(mcp_calls, "call", context_stub.call)
    monkeypatch.setattr(graph, "RETRY_DELAY", 0)
    monkeypatch.setattr(dispatcher, "RETRY_DELAY", 0)


@pytest.fixture(autouse=True)
def fresh_checkpoints():
    """Give every test its own saved threads, in memory."""
    checkpoints.in_memory.cache_clear()
    yield
    checkpoints.in_memory.cache_clear()


@pytest.fixture
def models(monkeypatch):
    """Give the agents stub models, in the order they are built."""

    def use(*llms: BaseChatModel) -> None:
        queue = list(llms)
        monkeypatch.setattr(harness, "model", lambda config: queue.pop(0))

    return use


@pytest.fixture(autouse=True)
def checks(monkeypatch):
    """Give every claim a stub check that passes it, unless a test scripts one."""
    current = {"check": check()}
    monkeypatch.setattr(harness, "check_model", lambda: current["check"])

    def use(*answers) -> StubCheck:
        current["check"] = check(*answers)
        return current["check"]

    return use
