import pytest
from agent import api, checkpoints
from agent.copilot import graph, success, turns, waiting
from agent.tests.stubs import StubModel, reply, stub
from backend.main import app
from backend.tests import decisions, runs_helpers
from backend.tests.signin import DANA, MARCUS, as_agent, token
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

DANA_TOKEN = token(DANA)
MARCUS_TOKEN = token(MARCUS)
agent = TestClient(app, headers=as_agent())


def as_(sign_in: str) -> TestClient:
    return TestClient(app, headers={"Authorization": f"Bearer {sign_in}"})


@pytest.fixture
def copilot_models(monkeypatch):
    """Give the Copilot stub models, in the order its graphs are built."""

    def use(*llms: StubModel) -> None:
        queue = list(llms)
        monkeypatch.setattr(turns, "model", lambda: queue.pop(0))

    return use


@pytest.fixture
def sent(monkeypatch) -> list:
    """Every request the agent's side sends to the app, as the app sees it."""
    seen: list = []

    def recording() -> TestClient:
        client = TestClient(app)
        client.event_hooks = {"request": [seen.append], "response": []}
        return client

    monkeypatch.setattr(api, "client", recording)
    return seen


def ask(question: str, sign_in: str = DANA_TOKEN) -> tuple[str, str]:
    """Send a message as a handler, and return the conversation and its turn."""
    started = as_(sign_in).post("/api/conversations", json={"message": question})
    assert started.status_code == 202, started.text
    conversation = started.json()
    return conversation["conversation_id"], conversation["turns"][-1]["turn_id"]


def shown(conversation_id: str, sign_in: str = DANA_TOKEN) -> dict:
    return as_(sign_in).get(f"/api/conversations/{conversation_id}").json()


def turn(conversation_id: str, sign_in: str = DANA_TOKEN) -> dict:
    return shown(conversation_id, sign_in)["turns"][-1]


def hold(claim_id: str = "CLM-1003", payout: float = 1250) -> None:
    """Approve a claim over the limit as the agent, so it waits for sign-off."""
    agent.post(f"/api/claims/{claim_id}/start", json={"thread_id": "t1"})
    decisions.decide(agent, claim_id, "approve", payout)


def test_a_turn_looks_things_up_and_answers(copilot_models):
    copilot_models(stub(("get_claim", {"claim_id": "CLM-1012"}), final="All clear."))
    conversation_id, turn_id = ask("Tell me about CLM-1012.")
    turns.take_turn(conversation_id, turn_id, DANA_TOKEN)
    done = turn(conversation_id)
    assert (done["status"], done["answer"], done["model_calls"]) == (
        "done",
        "All clear.",
        2,
    )
    [card] = shown(conversation_id)["steps"]
    assert (card["kind"], card["tool"], card["input"], card["state"]) == (
        "claims",
        "get_claim",
        "CLM-1012",
        "done",
    )
    assert '"claim_id": "CLM-1012"' in card["detail"]


def test_every_call_carries_the_handlers_sign_in_and_never_the_agents_key(
    copilot_models, sent
):
    copilot_models(stub(("list_claims", {}), ("get_settings", {})))
    conversation_id, turn_id = ask("What's waiting?")
    sent.clear()
    turns.take_turn(conversation_id, turn_id, DANA_TOKEN)
    assert sent
    assert all(r.headers["Authorization"] == f"Bearer {DANA_TOKEN}" for r in sent)
    assert not any("x-api-key" in r.headers for r in sent)


def test_a_refusal_reaches_the_model_with_the_apps_reason(copilot_models):
    llm = stub(("send_back_claim", {"claim_id": "CLM-1001", "note": "Look again"}))
    copilot_models(llm)
    conversation_id, turn_id = ask("Send CLM-1001 back.")
    turns.take_turn(conversation_id, turn_id, DANA_TOKEN)
    [card] = shown(conversation_id)["steps"]
    assert card["state"] == "refused"
    assert "is waiting, not awaiting_signoff" in card["reason"]
    told = [m for m in llm.seen[1] if isinstance(m, ToolMessage)][-1]
    assert told.status == "error"
    assert "is waiting, not awaiting_signoff" in told.text


def test_a_turn_stops_at_25_model_calls(copilot_models):
    copilot_models(stub(*[("get_settings", {})] * 30))
    conversation_id, turn_id = ask("Keep going.")
    turns.take_turn(conversation_id, turn_id, DANA_TOKEN)
    failed = turn(conversation_id)
    assert failed["status"] == "failed"
    assert failed["error"] == "CallLimitReached: Stopped at 25 model calls"
    assert failed["model_calls"] == 25


def test_a_new_message_closes_a_tool_call_a_stopped_turn_left_open(copilot_models):
    copilot_models(stub(final="First."), stub(final="Second."))
    conversation_id, turn_id = ask("First question.")
    turns.take_turn(conversation_id, turn_id, DANA_TOKEN)
    worker = graph.build(StubModel(messages=iter([])), "", checkpoints.saver(), None)
    open_call = AIMessage(
        "", tool_calls=[{"name": "list_claims", "args": {}, "id": "x"}]
    )
    worker.update_state(turns.thread(conversation_id), {"messages": [open_call]})
    second = as_(DANA_TOKEN).post(
        f"/api/conversations/{conversation_id}/messages", json={"message": "Again?"}
    )
    turns.take_turn(conversation_id, second.json()["turns"][-1]["turn_id"], DANA_TOKEN)
    assert turn(conversation_id)["answer"] == "Second."
    messages = worker.get_state(turns.thread(conversation_id)).values["messages"]
    closed = next(m for m in messages if isinstance(m, ToolMessage))
    assert (closed.tool_call_id, closed.text) == ("x", turns.STOPPED)


@pytest.fixture
def paused(copilot_models) -> tuple[str, str]:
    """A turn paused on Dana's go-ahead to sign off CLM-1003, held at $1,250."""
    hold()
    copilot_models(stub(("sign_off_claim", {"claim_id": "CLM-1003"})))
    conversation_id, turn_id = ask("Sign off CLM-1003.")
    turns.take_turn(conversation_id, turn_id, DANA_TOKEN)
    return conversation_id, turn_id


def test_a_sign_off_pauses_with_a_card_read_from_the_records(paused):
    waiting_turn = turn(paused[0])
    assert waiting_turn["status"] == "waiting"
    card = waiting_turn["confirmation"]
    claim = agent.get("/api/claims/CLM-1003").json()
    customer = agent.get(f"/api/customers/{claim['customer_id']}").json()
    assert card == {
        "claim_id": "CLM-1003",
        "customer": customer["name"],
        "amount": 1250,
        "reason": claim["reasons"],
    }
    assert claim["payment"] is None


def test_a_fresh_copilot_answered_sign_off_pays_once_and_does_nothing_again(
    paused, copilot_models
):
    conversation_id, turn_id = paused
    after = stub(final="Paid.")
    copilot_models(after)
    answer = as_(DANA_TOKEN).post(
        f"/api/conversations/{conversation_id}/turns/{turn_id}/confirmation",
        json={"answer": "sign_off"},
    )
    assert answer.status_code == 202
    turns.answer(conversation_id, turn_id, "sign_off", DANA_TOKEN)
    claim = agent.get("/api/claims/CLM-1003").json()
    assert claim["payment"]["amount"] == 1250
    assert claim["payment"]["signed_off_by"] == "HND-01"
    assert turn(conversation_id)["answer"] == "Paid."
    told = [m for m in after.seen[0] if isinstance(m, HumanMessage)][-1]
    assert "pressed Sign off and pay: CLM-1003 was paid $1,250.00" in told.text
    tools = [c["tool"] for c in shown(conversation_id)["steps"]]
    assert tools == ["sign_off_claim", "sign_off_claim"], "asked once, paid once"


def test_cancel_pays_nothing_and_the_model_is_told(paused, copilot_models):
    conversation_id, turn_id = paused
    after = stub(final="I haven't signed it off. What would you like instead?")
    copilot_models(after)
    as_(DANA_TOKEN).post(
        f"/api/conversations/{conversation_id}/turns/{turn_id}/confirmation",
        json={"answer": "cancel"},
    )
    turns.answer(conversation_id, turn_id, "cancel", DANA_TOKEN)
    assert agent.get("/api/claims/CLM-1003").json()["payment"] is None
    told = [m for m in after.seen[0] if isinstance(m, HumanMessage)][-1]
    claim = agent.get("/api/claims/CLM-1003").json()
    customer = agent.get(f"/api/customers/{claim['customer_id']}").json()["name"]
    assert told.text.endswith(
        f"pressed Cancel: CLM-1003 (a payout of $1,250.00 to {customer}) "
        "wasn't signed off, and still waits."
    )


def test_a_handler_who_cant_sign_off_is_told_before_any_pause(copilot_models):
    hold()
    copilot_models(stub(("sign_off_claim", {"claim_id": "CLM-1003"})))
    conversation_id, turn_id = ask("Sign off CLM-1003.", MARCUS_TOKEN)
    turns.take_turn(conversation_id, turn_id, MARCUS_TOKEN)
    assert turn(conversation_id, MARCUS_TOKEN)["status"] == "done"
    [card] = shown(conversation_id, MARCUS_TOKEN)["steps"]
    assert card["state"] == "refused"
    assert card["reason"].startswith("Marcus Oyelaran can't sign off payouts")


def test_the_sign_in_is_never_saved(paused, copilot_models):
    conversation_id, turn_id = paused
    copilot_models(stub(final="Paid."))
    as_(DANA_TOKEN).post(
        f"/api/conversations/{conversation_id}/turns/{turn_id}/confirmation",
        json={"answer": "sign_off"},
    )
    turns.answer(conversation_id, turn_id, "sign_off", DANA_TOKEN)
    saved = checkpoints.in_memory()
    kept = repr(saved.storage) + repr(saved.writes) + repr(saved.blobs)
    assert DANA_TOKEN not in kept
    assert DANA_TOKEN.encode() not in kept.encode()


def test_a_sign_in_the_app_refuses_ends_the_turn_before_any_model_call(
    copilot_models,
):
    llm = stub(final="Never.")
    copilot_models(llm)
    conversation_id, turn_id = ask("Hello.")
    turns.run(conversation_id, turn_id, "not-a-sign-in", graph.opening("Hello."))
    assert llm.seen == []
    assert turn(conversation_id)["status"] == "working"


def test_waiting_for_a_run_reports_how_it_ended(copilot_models, monkeypatch):
    monkeypatch.setattr(waiting, "POLL_EVERY", 0)
    run = runs_helpers.new_dispatch(1)
    runs_helpers.finish(run["run_id"])
    llm = stub(("wait_for_run", {"run_id": run["run_id"]}))
    copilot_models(llm)
    conversation_id, turn_id = ask("How did it go?")
    turns.take_turn(conversation_id, turn_id, DANA_TOKEN)
    told = [m for m in llm.seen[1] if isinstance(m, ToolMessage)][-1]
    assert '"status": "finished"' in told.text


def test_waiting_stops_after_15_minutes_and_says_where_to_follow_it(
    copilot_models, monkeypatch
):
    monkeypatch.setattr(waiting, "POLL_EVERY", 0)
    monkeypatch.setattr(waiting, "WAIT_LIMIT", 0.05)
    run = runs_helpers.new_dispatch(1)
    llm = stub(("wait_for_run", {"run_id": run["run_id"]}))
    copilot_models(llm)
    conversation_id, turn_id = ask("How did it go?")
    turns.take_turn(conversation_id, turn_id, DANA_TOKEN)
    told = [m for m in llm.seen[1] if isinstance(m, ToolMessage)][-1]
    assert "still running after 15 minutes" in told.text
    assert "the queue" in told.text
    assert len(llm.seen) == 2, "no model call while it waited"


def test_a_start_the_app_refuses_passes_the_reason_on(copilot_models):
    runs_helpers.new_dispatch(1)
    llm = stub(("start_dispatch", {"agents": 10}))
    copilot_models(llm)
    conversation_id, turn_id = ask("Work the queue with 10 agents.")
    turns.take_turn(conversation_id, turn_id, DANA_TOKEN)
    [card] = shown(conversation_id)["steps"]
    assert card["state"] == "refused"
    assert "Not now: a dispatch is running" in card["reason"]


def play_out(sign_in: str, run_id: str) -> dict:
    """Work every copy of an evaluation as the agent would, declining each, then
    finish it."""
    run = agent.get(f"/api/runs/{run_id}").json()
    for copy in run["claims"]:
        agent.post(f"/api/runs/{run_id}/claims/{copy['claim_id']}")
        agent.post(f"/api/claims/{copy['claim_id']}/start", json={"thread_id": "t"})
        decisions.decide(agent, copy["claim_id"], "decline", 0)
    return runs_helpers.finish(run_id)


def test_the_success_criteria_come_from_the_records(monkeypatch):
    monkeypatch.setattr(waiting, "wait_for", play_out)
    checked = success.check(DANA_TOKEN)
    straight, accuracy, over = checked["criteria"]
    assert straight["figure"] == "100%"  # nothing referred
    assert straight["met"] is True
    assert accuracy["target"] == "At least 60%, the objective in Settings"
    assert accuracy["figure"].endswith("%")
    assert over == {
        "criterion": "Every payout over the approval limit approved by a person",
        "target": "All, over $1,000.00",
        "figure": "None paid over the limit yet, so none was paid without a person",
        "met": True,
    }
    assert checked["source"].startswith("From evaluation RUN-")
    assert checked["all_met"] is accuracy["met"]


def test_a_failed_evaluation_gives_no_figures_for_the_first_two(monkeypatch):
    def failed(sign_in: str, run_id: str) -> dict:
        return {**agent.get(f"/api/runs/{run_id}").json(), "status": "failed"}

    monkeypatch.setattr(waiting, "wait_for", failed)
    checked = success.check(DANA_TOKEN)
    [over] = checked["criteria"]
    assert over["criterion"].startswith("Every payout over the approval limit")
    assert "ended failed" in checked["source"]
    assert checked["all_met"] is False


def test_a_refused_evaluation_still_reports_the_third():
    runs_helpers.new_dispatch(1)
    checked = success.check(DANA_TOKEN)
    assert len(checked["criteria"]) == 1
    assert "Not now: a dispatch is running" in checked["source"]


def test_the_model_runs_on_luna_at_low_effort_or_on_model_name(monkeypatch):
    monkeypatch.delenv("MODEL_NAME", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "key")
    luna = turns.model()
    assert (luna.model_name, luna.reasoning_effort) == ("openai/gpt-6-luna", "low")
    monkeypatch.setenv("MODEL_NAME", "openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_API_KEY", "key")
    assert turns.model().model_name == "openai/gpt-oss-120b"


def test_a_turn_counts_its_model_calls(copilot_models):
    copilot_models(StubModel(messages=iter([reply("Hi.")])))
    conversation_id, turn_id = ask("Hello.")
    turns.take_turn(conversation_id, turn_id, DANA_TOKEN)
    assert turn(conversation_id)["model_calls"] == 1
