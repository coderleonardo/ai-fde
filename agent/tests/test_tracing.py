from uuid import UUID

from fastapi.testclient import TestClient
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.runnables import RunnableConfig, RunnableLambda
from langfuse.langchain import CallbackHandler

from agent import harness, tracing
from agent.tests.stubs import decision, stub
from backend.main import app
from backend.tests.signin import as_both

client = TestClient(app, headers=as_both())

SESSION = {"langfuse_session_id": "CLM-1001/t1"}


def test_no_callbacks_without_the_langfuse_keys(monkeypatch):
    for key in tracing.KEYS:
        monkeypatch.delenv(key, raising=False)
    config = tracing.config("CLM-1001", "t1", [])
    assert config.get("callbacks") == []
    assert config.get("metadata") == SESSION
    tracing.flush()


def test_a_claim_in_a_run_is_tagged_with_the_run(monkeypatch):
    for key in tracing.KEYS:
        monkeypatch.delenv(key, raising=False)
    config = tracing.config("CLM-1001", "t1", ["RUN-1"])
    assert config.get("metadata") == {**SESSION, "langfuse_tags": ["RUN-1"]}


def test_one_session_for_a_claims_thread(monkeypatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://127.0.0.1:9")
    flushed = []

    class Client:
        def flush(self) -> None:
            flushed.append(True)

    monkeypatch.setattr(tracing, "get_client", Client)
    config = tracing.config("CLM-1001", "t1", [])
    callbacks = config.get("callbacks")
    assert isinstance(callbacks, list)
    assert isinstance(callbacks[0], CallbackHandler)
    assert config.get("metadata") == SESSION
    tracing.flush()
    assert flushed == [True]


def test_a_claim_worked_inside_a_run_is_its_own_trace(models, monkeypatch):
    """The queue runner calls the worker from a tool. Its trace must still be a root,
    or Langfuse leaves it out of the claim's session."""
    parents: list[UUID | None] = []

    class Recorder(BaseCallbackHandler):
        def on_chain_start(self, serialized, inputs, *, parent_run_id=None, **_):
            parents.append(parent_run_id)

    def config(claim_id: str, thread_id: str, tags: list[str]) -> RunnableConfig:
        return RunnableConfig(callbacks=[Recorder()])

    monkeypatch.setattr(tracing, "config", config)
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "thread-1"})
    models(stub(decision("decline", 0)))
    tool = RunnableLambda(lambda _: harness.work_claim("CLM-1001", "thread-1", None))
    tool.invoke(None)
    assert parents[0] is None
