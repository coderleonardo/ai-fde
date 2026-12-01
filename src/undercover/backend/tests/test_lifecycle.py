import pytest
from backend import agent_service, main
from backend.db import engine
from backend.main import app
from backend.tables import claims, payments
from backend.tests import decisions
from backend.tests.signin import DANA, MARCUS, PRIYA, as_agent, as_both, as_handler
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

client = TestClient(app, headers=as_both())
key_only = TestClient(app, headers=as_agent())
CLAIM = "/api/claims/CLM-1001"
REAL_SEND = agent_service.send


def decide(decision: str, payout: float):
    return decisions.decide(client, "CLM-1001", decision, payout)


@pytest.fixture
def started():
    assert (
        client.post(f"{CLAIM}/start", json={"thread_id": "t1"}).json()["status"]
        == "in_progress"
    )


@pytest.mark.usefixtures("started")
@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_decline_or_refer_is_decided(decision):
    claim = decide(decision, 0).json()
    assert claim["status"] == "decided"
    assert claim["decision"] == decision
    assert claim["policy_section"] == "3. Trip Delay"


@pytest.mark.usefixtures("started")
def test_approval_within_limit_is_decided_once_paid():
    assert decide("approve", 420).json()["status"] == "in_progress"
    claim = client.post(f"{CLAIM}/pay", json={"amount": 420}).json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420
    assert claim["payment"]["signed_off_by"] is None


@pytest.mark.usefixtures("started")
def test_a_payout_of_exactly_the_limit_needs_no_sign_off():
    decide("approve", 1000)
    assert client.post(f"{CLAIM}/pay", json={"amount": 1000}).status_code == 200


@pytest.mark.usefixtures("started")
def test_a_payout_over_the_limit_is_paid_once_by_the_sign_off(agent_calls):
    assert decide("approve", 1250).json()["status"] == "awaiting_signoff"
    response = client.post(f"{CLAIM}/pay", json={"amount": 1250})
    assert response.status_code == 403
    claim = client.get(CLAIM).json()
    assert claim["status"] == "awaiting_signoff"
    assert claim["payment"] is None

    paid = client.post(f"{CLAIM}/sign-off", headers=as_handler()).json()
    assert paid["status"] == "decided"
    assert paid["signed_off_by"] == "HND-01"
    assert paid["payment"]["amount"] == 1250
    assert paid["payment"]["signed_off_by"] == "HND-01"
    assert paid["payment"]["signed_off_at"] == paid["signed_off_at"]
    assert agent_calls == [{"operation": "resume_claim", "claim_id": "CLM-1001"}]
    steps = [s["text"] for s in client.get(f"{CLAIM}/steps").json()]
    assert steps[-1] == "Signed off by Dana Whitfield and paid $1,250.00"

    again = client.post(f"{CLAIM}/sign-off", headers=as_handler())
    assert again.status_code == 409
    assert client.post(f"{CLAIM}/pay", json={"amount": 1250}).status_code == 403
    with engine().connect() as db:
        assert db.execute(select(func.count()).select_from(payments)).scalar() == 1


@pytest.mark.usefixtures("started")
def test_a_sign_off_stands_if_the_agent_cant_be_reached(monkeypatch, caplog):
    monkeypatch.setattr(agent_service, "send", REAL_SEND)
    monkeypatch.setenv("UNDERCOVER_AGENT", "http://127.0.0.1:9")
    decide("approve", 1250)
    response = client.post(f"{CLAIM}/sign-off", headers=as_handler())
    assert response.status_code == 200
    assert response.json()["payment"]["amount"] == 1250
    assert client.get(CLAIM).json()["signed_off_by"] == "HND-01"
    assert "didn't take" in caplog.text


@pytest.mark.usefixtures("started")
def test_a_sign_off_goes_through_only_while_the_claim_waits_for_it(monkeypatch):
    """Two answers at the same moment both read the claim as waiting; the update
    that changes it lets only the first through."""
    decide("approve", 1250)
    monkeypatch.setattr(main.claims, "require_status", lambda claim, status: None)
    with engine().begin() as conn:  # another answer got there first
        conn.execute(
            update(claims)
            .where(claims.c.claim_id == "CLM-1001")
            .values(status="decided")
        )
    response = client.post(f"{CLAIM}/sign-off", headers=as_handler())
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is no longer waiting for sign-off"
    with engine().connect() as db:
        assert db.execute(select(func.count()).select_from(payments)).scalar() == 0


@pytest.mark.usefixtures("started")
def test_a_payment_over_the_limit_is_refused_whatever_its_status():
    decide("approve", 1250)
    with engine().begin() as conn:
        conn.execute(
            update(claims)
            .where(claims.c.claim_id == "CLM-1001")
            .values(status="in_progress")
        )
    assert client.post(f"{CLAIM}/pay", json={"amount": 1250}).status_code == 403


@pytest.mark.parametrize("claim_id", ["CLM-1901", "CLM-9999"])
def test_a_payment_over_the_limit_is_refused_before_the_claim_is_read(claim_id):
    response = client.post(f"/api/claims/{claim_id}/pay", json={"amount": 4800})
    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Payments over the approval limit of $1,000.00 are paid on a handler's sign-off"
    )


@pytest.mark.usefixtures("started")
@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_cannot_pay_a_decline_or_referral(decision):
    decide(decision, 0)
    assert client.post(f"{CLAIM}/pay", json={"amount": 0}).status_code == 409


@pytest.mark.usefixtures("started")
def test_cannot_pay_a_different_amount_and_a_repeat_counts_as_done():
    decide("approve", 420)
    assert client.post(f"{CLAIM}/pay", json={"amount": 500}).status_code == 422
    first = client.post(f"{CLAIM}/pay", json={"amount": 420})
    again = client.post(f"{CLAIM}/pay", json={"amount": 420})
    assert again.status_code == 200
    assert again.json()["payment"] == first.json()["payment"]
    assert client.post(f"{CLAIM}/pay", json={"amount": 500}).status_code == 409


def test_decision_needs_a_claim_in_progress():
    assert decide("decline", 0).status_code == 409


def test_cannot_start_twice():
    client.post(f"{CLAIM}/start", json={"thread_id": "t1"})
    assert client.post(f"{CLAIM}/start", json={"thread_id": "t1"}).status_code == 409


@pytest.mark.usefixtures("started")
@pytest.mark.parametrize(
    ("decision", "payout"), [("decline", 10), ("refer", 10), ("approve", 0)]
)
def test_payout_must_fit_the_decision(decision, payout):
    assert decide(decision, payout).status_code == 422


@pytest.mark.usefixtures("started")
def test_sign_off_rules():
    decide("approve", 1250)
    assert key_only.post(f"{CLAIM}/sign-off").status_code == 401
    for email in (MARCUS, PRIYA):
        response = client.post(f"{CLAIM}/sign-off", headers=as_handler(email))
        assert response.status_code == 403
    assert response.json()["detail"] == (
        "Priya Raman can't sign off payouts over the approval limit"
    )
    assert client.get(CLAIM).json()["status"] == "awaiting_signoff"
    response = client.post(f"{CLAIM}/sign-off", headers=as_handler(DANA))
    assert response.json()["signed_off_by"] == "HND-01"


def test_sign_off_needs_a_claim_waiting_for_it():
    response = client.post(f"{CLAIM}/sign-off", headers=as_handler())
    assert response.status_code == 409


def test_steps_are_listed_in_order():
    for text in ["First", "Second"]:
        client.post(f"{CLAIM}/steps", json={"kind": "note", "text": text, "detail": {}})
    assert [s["text"] for s in client.get(f"{CLAIM}/steps").json()] == [
        "First",
        "Second",
    ]
    assert client.get("/api/claims/CLM-0000/steps").status_code == 404


LOOKUP = {
    "tool": "lookup_term",
    "looked_up": "The term Carrier",
    "files": [
        {
            "file": "glossary.yaml",
            "source": {
                "system": "The policy wording",
                "owner": "Legal",
                "reviewed": "2026-09-01",
            },
        }
    ],
}


@pytest.mark.parametrize(
    ("kind", "detail"),
    [
        ("note", {}),
        (
            "tool_call",
            {
                "tool": "undercover-context___lookup_term",
                "arguments": {"term": "Carrier"},
            },
        ),
        ("lookup", LOOKUP),
        ("memory_search", {"query": "earlier claims", "found": ["A fact."]}),
        ("memory_save", {"saved": ["The claim.", "The decision."]}),
        ("refusal", {"by": "gateway", "tool": "pay_claim"}),
    ],
)
def test_each_kind_of_step_keeps_its_detail(kind, detail):
    body = {"kind": kind, "text": "A step", "detail": detail}
    assert client.post(f"{CLAIM}/steps", json=body).status_code == 200
    step = client.get(f"{CLAIM}/steps").json()[-1]
    assert (step["kind"], step["detail"]) == (kind, detail)


def test_a_step_of_an_unknown_kind_is_refused():
    body = {"kind": "reading", "text": "A step", "detail": {}}
    assert client.post(f"{CLAIM}/steps", json=body).status_code == 422


def release():
    return client.post(f"{CLAIM}/release", json={"error": "Rate limited"})


def test_release_needs_a_claim_in_progress():
    assert release().status_code == 409


@pytest.mark.usefixtures("started")
def test_a_first_failure_returns_the_claim_to_the_queue():
    claim = release().json()
    assert claim["status"] == "waiting"
    assert claim["failures"] == 1
    assert claim["decision"] is None
    steps = [s["text"] for s in client.get(f"{CLAIM}/steps").json()]
    assert steps == ["Failed (try 1 of 2): Rate limited"]


@pytest.mark.usefixtures("started")
def test_a_second_failure_leaves_the_claim_for_a_handler():
    release()
    client.post(f"{CLAIM}/start", json={"thread_id": "t1"})
    claim = release().json()
    assert claim["status"] == "decided"
    assert claim["decision"] == "refer"
    assert claim["payout"] == 0
    assert claim["failures"] == 2
    assert "after 2 tries (last error: Rate limited)" in claim["reasons"]
    assert claim["policy_section"] == "Not decided by the agent"


@pytest.mark.usefixtures("started")
def test_release_keeps_a_decision():
    decide("approve", 420)
    assert release().status_code == 409


@pytest.mark.usefixtures("started")
def test_a_claim_is_never_decided_twice():
    decide("approve", 420)
    assert client.get(CLAIM).json()["status"] == "in_progress"
    assert decide("decline", 0).status_code == 409
    assert client.get(CLAIM).json()["decision"] == "approve"


@pytest.mark.usefixtures("started")
@pytest.mark.parametrize(("decision", "payout"), [("decline", 0), ("approve", 1250)])
def test_a_repeated_decision_counts_as_done(decision, payout):
    first = decide(decision, payout).json()
    again = decide(decision, payout)
    assert again.status_code == 200
    assert again.json() == first


def test_starting_stores_the_agents_thread():
    claim = client.post(f"{CLAIM}/start", json={"thread_id": "t1"}).json()
    assert claim["thread_id"] == "t1"


@pytest.mark.usefixtures("started")
def test_a_payment_the_gateway_refused_waits_for_a_sign_off():
    decide("approve", 420)
    held = client.post(f"{CLAIM}/hold").json()
    assert held["status"] == "awaiting_signoff"
    assert held["payment_refused_by_gateway"] is True
    paid = client.post(f"{CLAIM}/sign-off", headers=as_handler()).json()
    assert paid["payment"]["amount"] == 420


def test_only_the_agent_holds_a_payment():
    response = TestClient(app, headers=as_handler()).post(f"{CLAIM}/hold")
    assert response.status_code == 401


@pytest.mark.usefixtures("started")
@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_only_an_approved_unpaid_claim_in_progress_is_held(decision):
    assert client.post(f"{CLAIM}/hold").status_code == 409
    decide(decision, 0)
    assert client.post(f"{CLAIM}/hold").status_code == 409


@pytest.mark.usefixtures("started")
def test_a_paid_claim_is_not_held():
    decide("approve", 420)
    client.post(f"{CLAIM}/pay", json={"amount": 420})
    assert client.post(f"{CLAIM}/hold").status_code == 409
