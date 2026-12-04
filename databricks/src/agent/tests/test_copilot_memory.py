import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import SystemMessage

from agent.copilot import memory, turns
from agent.tests.memory_stub import UNREACHABLE, StandInMemory
from agent.tests.stubs import StubModel, stub
from backend.main import app
from backend.tests.signin import DANA, token

DANA_TOKEN = token(DANA)
dana = TestClient(app, headers={"X-UnderCover-Sign-In": DANA_TOKEN})


@pytest.fixture
def remembered(monkeypatch) -> StandInMemory:
    """Turn the Copilot's memory on, with a stand-in for the Postgres store that
    holds a preference for Dana and one for Marcus."""
    stand_in = StandInMemory(
        {
            ("handlers", "HND-01"): {"CONV-1": "Dana likes answers as short tables"},
            ("handlers", "HND-02"): {"CONV-2": "Marcus likes long paragraphs"},
        }
    )
    monkeypatch.setattr(memory, "store", lambda: stand_in)
    return stand_in


def turn(llm: StubModel, monkeypatch, question: str = "What needs me?") -> str:
    monkeypatch.setattr(turns, "model", lambda: llm)
    conversation = dana.post("/api/conversations", json={"message": question}).json()
    conversation_id = conversation["conversation_id"]
    turns.take_turn(conversation_id, conversation["turns"][0]["turn_id"], DANA_TOKEN)
    return conversation_id


def test_the_recall_is_the_signed_in_handlers_and_shows_as_a_card(
    remembered, monkeypatch
):
    llm = stub(final="Here you are.")
    conversation_id = turn(llm, monkeypatch, "Show me what Marcus likes")
    assert remembered.searches == [("handlers", "HND-01")]
    system = llm.seen[0][0]
    assert isinstance(system, SystemMessage)
    assert "Dana likes answers as short tables" in system.text
    assert "Marcus likes long paragraphs" not in system.text
    [card] = dana.get(f"/api/conversations/{conversation_id}").json()["steps"]
    assert (card["kind"], card["tool"], card["state"]) == ("memory", "recall", "done")
    assert "short tables" in card["detail"]


def test_a_turn_saves_the_message_and_the_answer_and_nothing_else(
    remembered, monkeypatch
):
    llm = stub(("list_claims", {}), final="Nothing needs you.")
    conversation_id = turn(llm, monkeypatch)
    assert remembered.puts == [
        (
            ("handlers", "HND-01"),
            conversation_id,
            "The handler said: What needs me?\n"
            "The Copilot answered: Nothing needs you.",
        )
    ]
    saved = repr(remembered.puts)
    assert DANA_TOKEN not in saved
    assert "CLM-" not in saved, "no tool results"


def test_a_memory_that_cant_be_reached_leaves_the_turn_as_it_is(
    remembered, monkeypatch
):
    remembered.unreachable = UNREACHABLE
    conversation_id = turn(stub(final="Done."), monkeypatch)
    shown = dana.get(f"/api/conversations/{conversation_id}").json()
    assert shown["turns"][0]["status"] == "done"
    assert shown["steps"][0]["state"] == "failed"


def test_no_memory_without_its_setting(monkeypatch):
    monkeypatch.delenv("LAKEBASE_ENDPOINT", raising=False)
    assert memory.store() is None
    conversation_id = turn(stub(final="Done."), monkeypatch)
    assert dana.get(f"/api/conversations/{conversation_id}").json()["steps"] == []
