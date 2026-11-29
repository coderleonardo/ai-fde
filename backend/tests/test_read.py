import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.signin import as_both

client = TestClient(app, headers=as_both())
DATA = Path(__file__).resolve().parents[2] / "data"


def test_queue_holds_the_seeded_claims_all_waiting():
    claims = client.get("/api/claims").json()
    queue_ids = {
        c["claim_id"]
        for name in ("claims.json", "security/claims.json")
        for c in json.loads((DATA / name).read_text())
    }
    assert len(claims) == 26
    assert {c["claim_id"] for c in claims} == queue_ids
    assert {c["status"] for c in claims} == {"waiting"}
    assert claims[0]["customer_name"] == "Maya Patel"


def test_get_claim():
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["amount_claimed"] == 420.0
    assert len(claim["items"]) == 3
    assert claim["documents"][0]["type"] == "carrier_report"
    assert claim["decision"] is None
    assert claim["payment"] is None


def test_get_policy_includes_the_plan():
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"]["name"] == "UnderCover Premium"
    assert policy["plan"]["deductible"] == 50.0
    assert policy["deductible_applies_to"] == ["baggage", "emergency_medical"]


def test_get_policy_includes_add_ons():
    policies = json.loads((DATA / "policies.json").read_text())
    with_add_on = next(p for p in policies if p["add_ons"])
    policy = client.get(f"/api/policies/{with_add_on['policy_id']}").json()
    assert [a["add_on"] for a in policy["add_ons"]] == with_add_on["add_ons"]


def test_get_customer_includes_history():
    customer = client.get("/api/customers/CUS-3001").json()
    assert customer["name"] == "Maya Patel"
    assert customer["previous_claims"][0]["claim_id"] == "CLM-0412"


def test_the_old_policy_wording_operation_is_gone():
    assert client.get("/api/policy-wording").status_code == 404


def test_the_list_of_handlers_is_gone():
    assert client.get("/api/handlers").status_code == 404


@pytest.mark.parametrize(
    "path",
    ["/api/claims/CLM-0000", "/api/policies/POL-0000", "/api/customers/CUS-0000"],
)
def test_unknown_ids_are_404(path):
    assert client.get(path).status_code == 404


def test_every_operation_has_an_id_and_summary():
    for methods in client.get("/openapi.json").json()["paths"].values():
        for operation in methods.values():
            assert operation["operationId"]
            assert operation["description"]


def test_the_instructions_are_now_the_configurations():
    assert client.get("/api/agent/instructions").status_code == 404
    current = client.get("/api/configuration/current").json()
    assert current["instructions"].startswith("# Working a claim")
