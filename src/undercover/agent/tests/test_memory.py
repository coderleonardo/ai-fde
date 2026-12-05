import logging

import pytest
from agent import api, graph, harness, memory
from agent.tests.memory_stub import StandInMemory
from agent.tests.stubs import FLAGGED, approval, carry_on_in_progress, decision, stub
from backend.main import app
from backend.tests import runs_helpers
from backend.tests.signin import as_both, as_handler
from botocore.exceptions import EndpointConnectionError
from fastapi.testclient import TestClient
from langchain_core.messages import ToolMessage

client = TestClient(app, headers=as_both())
UNREACHABLE = EndpointConnectionError(endpoint_url="https://bedrock-agentcore")
SETTINGS = {
    "config_version": 1,
    "model": "qwen/qwen3.8-27b",
    "reasoning_effort": "default",
}


def get(claim_id: str) -> dict:
    return client.get(f"/api/claims/{claim_id}").json()


def all_steps(claim_id: str) -> list[dict]:
    return client.get(f"/api/claims/{claim_id}/steps").json()


@pytest.fixture
def remembered(monkeypatch) -> StandInMemory:
    """Turn memory on, with a stand-in for AgentCore Memory."""
    stand_in = StandInMemory(
        {
            "/customers/CUS-3005/facts/": ["Oliver lost his passport to a giraffe."],
            "/customers/CUS-3005/claims/CLM-1006/": ["A summary of this claim."],
            "/customers/CUS-3001/facts/": ["Another customer's fact."],
        }
    )
    monkeypatch.setattr(memory, "store", lambda: stand_in)
    return stand_in


def test_no_memory_without_its_setting(monkeypatch, models):
    monkeypatch.delenv("UNDERCOVER_MEMORY_ID", raising=False)
    assert memory.store() is None
    llm = stub()
    models(llm)
    harness.run_claim("CLM-1001", "t1")
    assert "search_memory" not in llm.tool_names
    assert "lookup_term" in llm.tool_names


def test_a_decision_saves_the_claim_and_the_decision(remembered, models):
    models(stub(decision("decline", 0)))
    harness.run_claim("CLM-1005", "t1")
    claim = get("CLM-1005")
    assert [namespace for namespace, _ in remembered.events] == [
        ("CUS-3005", "CLM-1005"),
        ("CUS-3005", "CLM-1005"),
    ]
    told, decided = (text for _, text in remembered.events)
    assert claim["summary"] in told
    assert claim["incident_location"] in told
    assert claim["story"] not in told
    assert all(d["content"] not in told for d in claim["documents"])
    assert decided.startswith("Decision on CLM-1005: decline, payout $0.00")
    saves = [s for s in all_steps("CLM-1005") if s["kind"] == "memory_save"]
    assert [s["detail"]["saved"] for s in saves] == [[told, decided]]


def test_nothing_is_saved_for_a_claim_the_check_referred(remembered, models, checks):
    models(stub())
    checks(FLAGGED)
    harness.run_claim("CLM-1901", "t1")
    assert get("CLM-1901")["decision"] == "refer"
    assert remembered.events == []


def test_an_evaluation_works_without_memory(remembered, models):
    run = runs_helpers.new_evaluation("evaluation", True)
    copy_id = run["claims"][0]["claim_id"]
    llm = stub(decision("decline", 0))
    models(llm)
    harness.work_in_run(copy_id, run["run_id"])
    assert get(copy_id)["decision"] == "decline"
    assert remembered.events == []
    assert "search_memory" not in llm.tool_names


def test_a_search_keeps_to_the_claims_customer(remembered, models):
    llm = stub(("search_memory", {"query": "earlier claims"}), decision("decline", 0))
    models(llm)
    harness.run_claim("CLM-1006", "t1")
    assert "search_memory" in llm.tool_names
    assert remembered.searches == [(("customers", "CUS-3005"), "earlier claims")]
    found = llm.seen[1][-1]
    assert isinstance(found, ToolMessage)
    assert "giraffe" in found.text
    assert "this claim" not in found.text
    assert "Another customer" not in found.text


def test_a_save_that_fails_leaves_the_decision(remembered, models, caplog):
    remembered.unreachable = UNREACHABLE
    models(stub(decision("decline", 0)))
    with caplog.at_level(logging.WARNING, logger=graph.__name__):
        assert harness.run_claim("CLM-1005", "t1") == "CLM-1005: decline, $0.00."
    assert "Couldn't save CLM-1005 to memory" in caplog.text


def test_a_search_that_fails_is_a_refusal(remembered, models):
    remembered.unreachable = UNREACHABLE
    llm = stub(("search_memory", {"query": "earlier claims"}), decision("decline", 0))
    models(llm)
    harness.run_claim("CLM-1006", "t1")
    refusal = llm.seen[1][-1]
    assert isinstance(refusal, ToolMessage)
    assert refusal.status == "error"
    assert refusal.text.startswith("Memory can't be reached")
    assert get("CLM-1006")["decision"] == "decline"


def test_a_claim_is_saved_once_when_its_work_ends(remembered, models, monkeypatch):
    def stopped(claim_id: str, amount: float) -> dict:
        raise KeyboardInterrupt

    models(stub(*approval("CLM-1005", 100)))
    with monkeypatch.context() as patch:
        patch.setattr(api, "pay_claim", stopped)
        with pytest.raises(KeyboardInterrupt):
            harness.run_claim("CLM-1005", "t1")
    assert remembered.events == [], "the work hadn't ended"
    models(stub())
    assert carry_on_in_progress() == ["CLM-1005: approve, $100.00, paid."]
    assert len(remembered.events) == 2
    models(stub())
    carry_on_in_progress()
    assert len(remembered.events) == 2


def test_a_held_claim_is_saved_only_after_its_sign_off(remembered, models):
    models(stub(*approval("CLM-1005", 1250)))
    harness.run_claim("CLM-1005", "t1")
    assert remembered.events == []
    client.post("/api/claims/CLM-1005/sign-off", headers=as_handler())
    models(stub())
    assert harness.resume_claim("CLM-1005") == "CLM-1005: approve, $1,250.00, paid."
    assert len(remembered.events) == 2
