import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel

from agent import api, checkpoints, dispatcher, graph, harness
from backend.main import app


@pytest.fixture(autouse=True)
def in_process_backend(monkeypatch):
    """Send the agent's backend calls to the backend in this process."""
    monkeypatch.setattr(api, "client", lambda: TestClient(app))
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
