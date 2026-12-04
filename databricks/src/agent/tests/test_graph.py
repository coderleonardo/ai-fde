import pytest
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableConfig

from agent import api, checkpoints, graph, harness
from agent.tests.stubs import approval, check, decision, stub
from backend.main import app
from backend.tests.signin import as_both, as_handler

client = TestClient(app, headers=as_both())
CLAIM = "CLM-1001"
THREAD = "thread-1"
CONFIG = RunnableConfig(configurable={"thread_id": THREAD})


def get() -> dict:
    return client.get(f"/api/claims/{CLAIM}").json()


def steps() -> list[str]:
    return [s["text"] for s in client.get(f"/api/claims/{CLAIM}/steps").json()]


def saved_graph():
    """The claim graph as a fresh process would build it, on the saved threads."""
    return graph.build(stub(), check(), "Instructions.", checkpoints.saver(), None)


def sign_off() -> None:
    response = client.post(f"/api/claims/{CLAIM}/sign-off", headers=as_handler())
    assert response.status_code == 200


@pytest.fixture
def held(models) -> None:
    """A claim approved at $1,250, paused for a handler's sign-off."""
    models(stub(("get_claim", {}), *approval(CLAIM, 1250)))
    line = harness.run_claim(CLAIM, THREAD)
    assert line == "CLM-1001: approve, $1,250.00, waiting for a handler's sign-off."


@pytest.mark.usefixtures("held")
def test_a_payout_over_the_limit_pauses_for_a_sign_off():
    assert saved_graph().get_state(CONFIG).next == ("sign_off",)
    claim = get()
    assert claim["status"] == "awaiting_signoff"
    assert claim["thread_id"] == THREAD
    assert claim["payment"] is None
    assert steps()[-1] == "Waiting for a handler's sign-off"


@pytest.mark.usefixtures("held")
def test_a_resume_after_the_sign_off_finishes_without_paying(models, monkeypatch):
    sign_off()
    after = stub()
    models(after)

    def no_payment(claim_id: str, amount: float) -> dict:
        raise AssertionError("the sign-off paid the claim, so nothing pays it again")

    monkeypatch.setattr(api, "pay_claim", no_payment)
    assert harness.resume_claim(CLAIM) == "CLM-1001: approve, $1,250.00, paid."
    claim = get()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 1250
    assert claim["payment"]["signed_off_by"] == "HND-01"
    assert claim["payment"]["signed_off_at"] == claim["signed_off_at"]
    assert after.seen == []
    assert saved_graph().get_state(CONFIG).next == ()

    models(stub())
    with pytest.raises(harness.NotPaused, match="isn't paused"):
        harness.resume_claim(CLAIM)
    assert get()["payment"] == claim["payment"]


@pytest.mark.usefixtures("held")
def test_the_pause_is_an_interrupt_saved_on_the_claims_thread():
    state = saved_graph().get_state(CONFIG)
    assert len(state.interrupts) == 1
    assert state.interrupts[0].value == {"claim_id": CLAIM}


@pytest.mark.usefixtures("held")
def test_a_paused_claim_isnt_resumed_before_a_handlers_answer(models):
    models(stub())
    with pytest.raises(harness.NotPaused, match="no handler's answer"):
        harness.resume_claim(CLAIM)
    assert get()["status"] == "awaiting_signoff"


def test_a_decided_claim_isnt_resumed(models):
    models(stub(decision("decline", 0)))
    harness.run_claim(CLAIM, THREAD)
    with pytest.raises(harness.NotPaused):
        harness.resume_claim(CLAIM)


@pytest.mark.usefixtures("held")
def test_a_signed_off_claim_whose_thread_has_no_pause_isnt_resumed(models):
    sign_off()
    checkpoints.in_memory.cache_clear()  # the saved thread is gone
    models(stub())
    with pytest.raises(harness.NotPaused, match="isn't paused"):
        harness.resume_claim(CLAIM)
