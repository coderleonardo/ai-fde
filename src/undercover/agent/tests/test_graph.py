import pytest
from agent import api, checkpoints, graph, harness
from agent.tests.stubs import StoppingModel, approval, check, context, decision, stub
from backend.main import app
from backend.tests.signin import as_both, as_handler
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables import RunnableConfig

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
    harness.resume_claim(CLAIM)
    assert get()["payment"] == claim["payment"]


def test_a_stopped_claim_carries_on_from_its_last_step(models):
    calls = [("get_claim", {}), ("get_policy", {"policy_id": "POL-2001"})]
    models(StoppingModel(messages=iter(stub(*calls).messages), stop_at=3))
    with pytest.raises(KeyboardInterrupt):
        harness.run_claim(CLAIM, THREAD)
    assert get()["status"] == "in_progress"
    assert get()["failures"] == 0

    carrying_on = stub(decision("decline", 0))
    models(carrying_on)
    assert harness.work(CLAIM, THREAD, None, None) == "CLM-1001: decline, $0.00."
    seen = carrying_on.seen[0]
    assert [m.name for m in seen if isinstance(m, ToolMessage)] == [
        "get_claim",
        "get_policy",
    ]
    claim = get()
    assert claim["decision"] == "decline"
    assert claim["failures"] == 0
    assert claim["thread_id"] == THREAD
    assert steps().count("Calling get_claim({})") == 1


def test_a_claim_that_fails_with_an_error_starts_afresh(models):
    models(stub(("get_claim", {})))
    harness.run_claim(CLAIM, THREAD)
    claim = get()
    assert claim["status"] == "waiting"
    assert claim["failures"] == 1
    models(stub(decision("decline", 0)))
    harness.run_claim(CLAIM, "thread-2")
    assert get()["thread_id"] == "thread-2"
    assert get()["decision"] == "decline"


def test_a_refusal_reaches_the_model_and_the_run_goes_on(models):
    llm = stub(
        ("read_section", {"document": "manual", "number": 99}),
        decision("decline", 0),
    )
    models(llm)
    harness.run_claim(CLAIM, THREAD)
    refusal = llm.seen[1][-1]
    assert isinstance(refusal, ToolMessage)
    assert refusal.status == "error"
    assert refusal.text.startswith("No section 99 in the manual")
    assert get()["decision"] == "decline"


def test_the_agent_node_retries_the_model():
    worker = graph.build(stub(), check(), "Instructions.", checkpoints.saver(), None)
    assert worker.builder.nodes["agent"].retry_policy


def test_the_model_sees_its_instructions_first():
    llm = stub()
    worker = graph.build(llm, check(), "Instructions.", checkpoints.saver(), None)
    worker.invoke(
        {"messages": [AIMessage("Hi")], "claim_id": CLAIM, "model_calls": 0},
        CONFIG,
        context=context(CLAIM),
    )
    assert llm.seen[0][0].text == "Instructions."


def test_a_claim_stopped_after_its_decision_is_paid_without_the_model(
    models, monkeypatch
):
    """Approved, then stopped before it was paid: the next run pays it without
    calling the model, which could fail again (the live trial's CLM-1014)."""

    def stopped(claim_id: str, amount: float) -> dict:
        raise KeyboardInterrupt

    models(stub(*approval(CLAIM, 400)))
    with monkeypatch.context() as patch:
        patch.setattr(graph.api, "pay_claim", stopped)
        with pytest.raises(KeyboardInterrupt):
            harness.run_claim(CLAIM, THREAD)
    assert get()["payment"] is None
    later = stub()
    models(later)
    assert harness.recover() == ["CLM-1001: approve, $400.00, paid."]
    assert later.seen == []
