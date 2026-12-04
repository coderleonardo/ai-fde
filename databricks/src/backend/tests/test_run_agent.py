from fastapi.testclient import TestClient

from backend import main
from backend.tests.signin import as_agent, as_handler

client = TestClient(main.app)


def test_run_agent_hands_the_claim_to_the_agent(agent_calls):
    response = client.post("/api/claims/CLM-1001/run", headers=as_handler())
    assert response.status_code == 202
    assert response.json()["claim_id"] == "CLM-1001"
    assert agent_calls == [{"operation": "run_claim", "claim_id": "CLM-1001"}]


def test_run_agent_needs_a_sign_in(agent_calls):
    assert client.post("/api/claims/CLM-1001/run").status_code == 401
    response = client.post("/api/claims/CLM-1001/run", headers=as_agent())
    assert response.status_code == 401
    assert agent_calls == []


def test_run_agent_needs_a_waiting_claim(agent_calls):
    client.post(
        "/api/claims/CLM-1001/start", json={"thread_id": "t1"}, headers=as_agent()
    )
    assert (
        client.post("/api/claims/CLM-1001/run", headers=as_handler()).status_code == 409
    )
    assert agent_calls == []
