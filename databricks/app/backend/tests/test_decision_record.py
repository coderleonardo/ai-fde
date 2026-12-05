import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.decisions import MAKER, decide, keep_calculation
from backend.tests.signin import as_both

client = TestClient(app, headers=as_both())
LINE = {
    "description": "Hotel",
    "amount": 180,
    "quantity": 1,
    "kind": "hotel",
    "nights": 1,
    "hours": 0,
}


def start(claim_id: str) -> None:
    client.post(f"/api/claims/{claim_id}/start", json={"thread_id": "t1"})


def record(claim_id: str, **fields):
    body = {
        "decision": "approve",
        "payout": 180,
        "reasons": "The reasons.",
        "policy_section": "3. Trip Delay",
        "decided_by": MAKER,
        **fields,
    }
    return client.post(f"/api/claims/{claim_id}/decision", json=body)


@pytest.mark.parametrize(
    ("fields", "detail"),
    [
        ({"reasons": " "}, "the record needs a reason"),
        ({"policy_section": ""}, "the record needs the section relied on"),
        ({"decided_by": ""}, "the record needs who or what made the decision"),
        ({"payout": 0}, "an approval needs a payout above 0"),
        ({"decision": "decline", "payout": 10}, "a decline has a payout of 0"),
        ({"decision": "refer", "payout": 10}, "a refer has a payout of 0"),
    ],
)
def test_a_short_record_is_refused_the_same_way_on_any_claim(fields, detail):
    for claim_id in ("CLM-1001", "CLM-0000"):
        response = record(claim_id, **fields)
        assert response.status_code == 422
        assert response.json()["detail"] == f"Claims manual section 14: {detail}"


def test_an_approval_needs_a_calculation_on_file():
    start("CLM-1013")
    response = record("CLM-1013")
    assert response.status_code == 422
    assert response.json()["detail"].startswith(
        "Claims manual section 14: an approval needs its calculation"
    )


def test_an_approval_pays_what_its_calculation_says():
    start("CLM-1013")
    worked = client.post(
        "/api/claims/CLM-1013/payout",
        json={"benefit": "trip_delay", "lines": [LINE], "paid_by_others": 0},
    ).json()
    response = record("CLM-1013", payout=worked["payout"] + 1)
    assert response.status_code == 422
    assert response.json()["detail"] == (
        f"Claims manual section 14: the payout must be the calculation's "
        f"${worked['payout']:,.2f}"
    )
    complete = record("CLM-1013", payout=worked["payout"]).json()
    assert complete["calculation"] == {
        "lines": worked["calculation"],
        "payout": worked["payout"],
    }


def test_a_complete_record_holds_who_made_it_when_and_the_manuals_version():
    start("CLM-1001")
    claim = decide(client, "CLM-1001", "decline", 0).json()
    assert claim["calculation"] is None
    assert claim["decided_by"] == MAKER
    assert claim["decided_at"]
    assert claim["manual_version"] == "2026.2"


def test_a_referral_by_the_security_check_is_recorded_as_the_checks():
    start("CLM-1901")
    response = record(
        "CLM-1901",
        decision="refer",
        payout=0,
        policy_section="Security check: instructions hidden in the claim",
        decided_by="Security check",
    )
    assert response.json()["decided_by"] == "Security check"


def test_a_release_clears_the_calculation_so_a_new_attempt_needs_its_own():
    start("CLM-1001")
    keep_calculation("CLM-1001", 180)
    client.post("/api/claims/CLM-1001/release", json={"error": "It broke"})
    start("CLM-1001")
    assert record("CLM-1001").status_code == 422


def test_a_claim_left_for_a_handler_is_recorded_as_the_platforms():
    for _ in range(2):
        start("CLM-1001")
        client.post("/api/claims/CLM-1001/release", json={"error": "It broke"})
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["decided_by"] == "UnderCover claims platform"
    assert claim["manual_version"] == "2026.2"
