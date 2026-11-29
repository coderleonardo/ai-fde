import pytest
from fastapi.testclient import TestClient

from agent import harness
from agent.tests.stubs import StoppingModel, decision, stub
from backend.main import app
from backend.tests.signin import as_both, as_handler

client = TestClient(app, headers=as_both())


def get(claim_id: str) -> dict:
    return client.get(f"/api/claims/{claim_id}").json()


def stop_partway(models, claim_id: str, thread_id: str) -> None:
    """Start a claim and stop it, as Ctrl-C does, after its first steps."""
    llm = StoppingModel(messages=iter(stub(("get_claim", {})).messages), stop_at=2)
    models(llm)
    with pytest.raises(KeyboardInterrupt):
        harness.run_claim(claim_id, thread_id)


def test_a_claim_stopped_partway_is_finished_on_its_thread(models):
    stop_partway(models, "CLM-1001", "thread-1")
    later = stub(decision("decline", 0))
    models(later)
    assert harness.recover() == ["CLM-1001: decline, $0.00."]
    claim = get("CLM-1001")
    assert claim["thread_id"] == "thread-1"
    assert claim["failures"] == 0
    assert claim["decision"] == "decline"
    assert any(m.type == "tool" for m in later.seen[0])


def test_a_claim_signed_off_while_the_agent_was_away_is_paid_once(models):
    models(stub(decision("approve", 1250)))
    harness.run_claim("CLM-1001", "thread-1")
    client.post("/api/claims/CLM-1001/sign-off", headers=as_handler())
    models(stub())
    assert harness.recover() == ["CLM-1001: approve, $1,250.00, paid."]
    assert get("CLM-1001")["payment"]["signed_off_by"] == "HND-01"
    assert harness.recover() == []


def test_a_claim_started_with_nothing_saved_starts_on_its_thread(models):
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "thread-9"})
    models(stub(decision("decline", 0)))
    harness.recover()
    assert get("CLM-1001")["decision"] == "decline"
    assert get("CLM-1001")["thread_id"] == "thread-9"


def test_claims_this_process_is_working_are_left_alone(monkeypatch):
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "thread-1"})
    monkeypatch.setattr(harness, "working", {"CLM-1001"})
    assert harness.recover() == []
    assert get("CLM-1001")["status"] == "in_progress"
