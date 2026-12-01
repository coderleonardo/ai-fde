import pytest
from agent import api, claims, harness
from agent.tests.stubs import approval, decision, stub
from backend.main import app
from backend.tests.signin import as_both, as_handler
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage

client = TestClient(app, headers=as_both())
CLAIM = "CLM-1001"
NOTE = "The hotel receipt covers one night, not two."


def get() -> dict:
    return client.get(f"/api/claims/{CLAIM}").json()


def send_back() -> None:
    response = client.post(
        f"/api/claims/{CLAIM}/send-back", json={"note": NOTE}, headers=as_handler()
    )
    assert response.status_code == 200


def new_dispatch() -> str:
    settings = harness.run_settings(api.get_current_configuration())
    return api.create_dispatch(1, settings)["run_id"]


@pytest.fixture
def sent_back(models) -> None:
    """CLM-1001 approved at $1,250, paused, and sent back by Dana with a note."""
    models(stub(*approval(CLAIM, 1250)))
    harness.run_claim(CLAIM, "thread-1")
    send_back()


@pytest.mark.usefixtures("sent_back")
def test_the_agent_decides_again_with_the_note_and_a_new_allowance(models):
    llm = stub(*approval(CLAIM, 600))
    models(llm)
    assert harness.resume_claim(CLAIM) == "CLM-1001: approve, $600.00, paid."
    [note] = [m for m in llm.seen[0] if isinstance(m, HumanMessage)][-1:]
    assert note.text.startswith("Dana Whitfield, a senior handler, sent back")
    assert NOTE in note.text
    assert "approve at $1,250.00" in note.text
    claim = get()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 600
    assert claim["thread_id"] == "thread-1"
    assert claim["sent_back"][0]["payout"] == 1250


@pytest.mark.usefixtures("sent_back")
def test_the_model_calls_start_again_after_a_send_back(models, monkeypatch):
    monkeypatch.setattr(harness.graph, "CALL_LIMIT", 3)
    models(stub(*approval(CLAIM, 600)))
    assert harness.resume_claim(CLAIM).endswith("paid.")


@pytest.mark.usefixtures("sent_back")
def test_a_new_decision_over_the_limit_waits_for_sign_off_again(models):
    models(stub(*approval(CLAIM, 1100)))
    line = harness.resume_claim(CLAIM)
    assert line == "CLM-1001: approve, $1,100.00, waiting for a handler's sign-off."
    models(stub())
    assert harness.paused(harness.claim_worker(None), "thread-1")
    send_back()
    models(stub(decision("refer", 0)))
    assert harness.resume_claim(CLAIM) == "CLM-1001: refer, $0.00."
    assert [s["payout"] for s in get()["sent_back"]] == [1250, 1100]


@pytest.mark.usefixtures("sent_back")
def test_a_sent_back_claim_is_taken_once(models, monkeypatch):
    """The resume and a dispatch both find the claim sent back; the app lets only the
    first take it."""
    models(stub())
    harness.take_paused(CLAIM)
    with pytest.raises(api.Refused):
        api.take_claim(CLAIM, resuming=False)
    models(stub())
    with pytest.raises(harness.NotPaused):
        harness.take_paused(CLAIM)
    as_sent_back = {**get(), "status": "sent_back"}
    monkeypatch.setattr(harness.api, "get_claim", lambda claim_id: as_sent_back)
    run_id = new_dispatch()
    assert harness.work_in_run(CLAIM, run_id) == f"{CLAIM}: already taken."


@pytest.mark.usefixtures("sent_back")
def test_a_dispatch_leaves_a_claim_a_resume_holds(models):
    models(stub())
    harness.take_paused(CLAIM)
    assert CLAIM not in claims.to_dispatch(api.list_claims())


@pytest.mark.usefixtures("sent_back")
def test_a_send_back_the_agent_never_received_is_worked_by_the_next_dispatch(models):
    assert get()["status"] == "sent_back"
    assert CLAIM in claims.to_dispatch(api.list_claims())
    llm = stub(decision("decline", 0))
    models(llm)
    run_id = api.create_dispatch(
        1, harness.run_settings(api.get_current_configuration())
    )["run_id"]
    assert harness.work_in_run(CLAIM, run_id) == "CLM-1001: decline, $0.00."
    assert any(NOTE in m.text for m in llm.seen[0] if isinstance(m, HumanMessage))
    assert get()["thread_id"] == "thread-1"


def test_the_note_says_how_to_treat_it():
    note = claims.handler_note(
        {"decision": "approve", "payout": 1250, "note": NOTE, "sent_back_by": "Dana"}
    )
    assert "senior handler's review" in note
    assert "policy wording and the claims manual" in note
    assert "refer the claim to a handler and give the reason" in note
