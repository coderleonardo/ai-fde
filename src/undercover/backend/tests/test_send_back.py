from datetime import UTC, datetime, timedelta

import pytest
from backend import agent_service, main
from backend.db import engine
from backend.tables import claims
from backend.tests import decisions
from backend.tests.signin import MARCUS, as_agent, as_both, as_handler
from fastapi.testclient import TestClient
from sqlalchemy import update

client = TestClient(app := main.app, headers=as_both())
key_only = TestClient(app, headers=as_agent())
CLAIM = "/api/claims/CLM-1001"
REAL_SEND = agent_service.send
NOTE = "The hotel receipt covers two nights, not one."


def set_claim(**values: object) -> None:
    with engine().begin() as db:
        db.execute(
            update(claims).where(claims.c.claim_id == "CLM-1001").values(**values)
        )


def send_back(note: str = NOTE, email: str | None = None):
    headers = as_handler(email) if email else as_handler()
    return client.post(f"{CLAIM}/send-back", json={"note": note}, headers=headers)


def summary() -> dict:
    return next(
        c for c in client.get("/api/claims").json() if c["claim_id"] == "CLM-1001"
    )


@pytest.fixture
def held():
    """CLM-1001 approved over the limit and waiting for sign-off."""
    client.post(f"{CLAIM}/start", json={"thread_id": "t1"})
    decided = decisions.decide(client, "CLM-1001", "approve", 1250).json()
    assert decided["status"] == "awaiting_signoff"


@pytest.mark.usefixtures("held")
def test_a_send_back_keeps_the_decision_with_its_note(agent_calls):
    response = send_back()
    assert response.status_code == 200
    claim = response.json()
    assert claim["status"] == "sent_back"
    assert claim["decision"] is None
    assert claim["payout"] is None
    assert claim["calculation"] is None
    assert claim["decided_by"] is None
    [earlier] = claim["sent_back"]
    assert earlier["decision"] == "approve"
    assert earlier["payout"] == 1250
    assert earlier["reasons"] == "The reasons."
    assert earlier["decided_by"] == decisions.MAKER
    assert earlier["note"] == NOTE
    assert earlier["sent_back_by"] == "Dana Whitfield"
    assert earlier["sent_back_at"]
    steps = [s["text"] for s in client.get(f"{CLAIM}/steps").json()]
    assert steps[-1] == f"Sent back by Dana Whitfield: {NOTE}"
    assert agent_calls == [{"operation": "resume_claim", "claim_id": "CLM-1001"}]


@pytest.mark.usefixtures("held")
def test_a_claim_can_be_sent_back_more_than_once():
    send_back("First look.")
    key_only.post(f"{CLAIM}/take", json={"resuming": True})
    decisions.decide(client, "CLM-1001", "approve", 1100)
    claim = send_back("Second look.").json()
    assert [s["note"] for s in claim["sent_back"]] == ["First look.", "Second look."]
    assert [s["payout"] for s in claim["sent_back"]] == [1250, 1100]


@pytest.mark.usefixtures("held")
def test_a_send_back_needs_a_handler_who_can_sign_off_over_the_limit():
    response = send_back(email=MARCUS)
    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Marcus Oyelaran can't send back payouts over the approval limit"
    )
    assert client.get(CLAIM).json()["status"] == "awaiting_signoff"


@pytest.mark.usefixtures("held")
@pytest.mark.parametrize("note", ["", "x" * 1001])
def test_a_send_back_needs_a_note_of_up_to_1000_characters(note):
    assert send_back(note).status_code == 422


def test_a_claim_not_waiting_for_sign_off_cant_be_sent_back():
    response = send_back()
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is waiting, not awaiting_signoff"


@pytest.mark.usefixtures("held")
def test_an_evaluations_copy_cant_be_sent_back():
    set_claim(evaluation_id="RUN-1")
    assert send_back().status_code == 409


@pytest.mark.usefixtures("held")
def test_a_sign_off_and_a_send_back_at_the_same_moment(monkeypatch):
    """Both read the claim as waiting; the update that changes it lets only the
    first through."""
    monkeypatch.setattr(main.send_backs, "require_status", lambda claim, status: None)
    assert client.post(f"{CLAIM}/sign-off", headers=as_handler()).status_code == 200
    response = send_back()
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is no longer waiting for sign-off"
    claim = client.get(CLAIM).json()
    assert claim["payment"]["amount"] == 1250
    assert claim["sent_back"] == []


@pytest.mark.usefixtures("held")
def test_a_send_back_stands_if_the_agent_cant_be_reached(monkeypatch, caplog):
    monkeypatch.setattr(agent_service, "send", REAL_SEND)
    monkeypatch.setenv("UNDERCOVER_AGENT", "http://127.0.0.1:9")
    response = send_back()
    assert response.status_code == 200
    assert response.json()["status"] == "sent_back"
    assert "didn't take" in caplog.text


@pytest.mark.usefixtures("held")
def test_a_sent_back_claim_is_taken_once():
    send_back()
    first = key_only.post(f"{CLAIM}/take", json={"resuming": True})
    assert first.status_code == 200
    assert first.json()["status"] == "in_progress"
    second = key_only.post(f"{CLAIM}/take", json={"resuming": False})
    assert second.status_code == 409
    assert second.json()["detail"] == "CLM-1001 isn't waiting to be taken"


def test_only_the_agent_takes_a_claim():
    response = TestClient(app, headers=as_handler()).post(
        f"{CLAIM}/take", json={"resuming": True}
    )
    assert response.status_code == 401


@pytest.mark.usefixtures("held")
def test_a_resume_holds_its_claim_until_it_goes_quiet():
    send_back()
    key_only.post(f"{CLAIM}/take", json={"resuming": True})
    assert summary()["held_by_resume"] is True
    six_minutes_ago = (datetime.now(UTC) - timedelta(minutes=6)).isoformat()
    set_claim(resume_heard_at=six_minutes_ago)
    assert summary()["held_by_resume"] is False
    key_only.post(f"{CLAIM}/heartbeat")
    assert summary()["held_by_resume"] is True


@pytest.mark.usefixtures("held")
def test_a_claim_a_dispatch_takes_isnt_held_by_a_resume():
    send_back()
    key_only.post(f"{CLAIM}/take", json={"resuming": False})
    assert summary()["status"] == "in_progress"
    assert summary()["held_by_resume"] is False
