from fastapi.testclient import TestClient
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_core.messages import ToolMessage

from agent import api, dispatcher, improver, improver_api, tracing
from agent.tests.stubs import stub
from backend.main import app
from backend.tests import runs_helpers
from backend.tests.decisions import decide
from backend.tests.rounds_helpers import labels, wrong
from backend.tests.signin import as_agent, as_both, as_handler

client = TestClient(app, headers=as_both())
CHANGE = {
    "instructions": "Decide each claim on the wording, then the manual.",
    "model": "openai/gpt-oss-20b",
    "reasoning_effort": "low",
    "reason": "Fewer needless referrals",
}
RECIPE = {"recipe": "1. Read the results. 2. Improve.", "reason": "A shorter recipe"}


def decide_copies(run_id: str, right: int) -> None:
    """A stand-in for the dispatcher: work an evaluation's copies, `right` of them
    as the handlers did, at 10,000 tokens each."""
    run = api.get_run(run_id)
    key = labels(run["eval_set"])
    for i, copy in enumerate(run["claims"]):
        expected = key[copy["source_claim_id"]]
        decision, payout = expected if i < right else wrong(expected[0])
        claim = copy["claim_id"]
        api.add_run_claim(run_id, claim)
        api.start_claim(claim, "t")
        recorded = decide(
            TestClient(app, headers=as_agent()), claim, decision, payout
        ).json()
        if recorded["status"] == "in_progress":
            api.pay_claim(claim, payout)
        call = {"model": run["model"], "input_tokens": 10_000, "output_tokens": 0}
        api.record_usage(claim, run_id, call)


def stand_in_dispatcher(monkeypatch, right_by_version: dict[int, int]) -> list[str]:
    worked: list[str] = []

    def dispatch(run_id: str, concurrency: int) -> None:
        run = api.get_run(run_id)
        worked.append(f"v{run['config_version']} {run['eval_set']}")
        decide_copies(run_id, right_by_version[run["config_version"]])

    monkeypatch.setattr(dispatcher, "dispatch", dispatch)
    return worked


def spend_freely() -> None:
    settings = client.get("/api/settings").json()
    from backend.tests.signin import as_handler  # noqa: PLC0415

    client.put(
        "/api/settings",
        headers=as_handler(),
        json={**settings, "round_spending_limit": 100.0},
    )


def latest_round() -> dict:
    return improver_api.get_round(client.get("/api/rounds").json()[0]["round_id"])


def start_round() -> str:
    """Start a round as Dana does, then work it as the agent does."""
    response = client.post("/api/rounds/start", headers=as_handler())
    assert response.status_code == 202, response.json()
    round_id = response.json()["round_id"]
    improver.start_round(round_id)
    return round_id


def review(decision: str, reason: str = "") -> int:
    """Review the waiting proposal as Dana does, and return its id."""
    round_ = latest_round()
    waiting = next(p for p in round_["proposals"] if p["status"] == "waiting")
    response = client.post(
        f"/api/rounds/{round_['round_id']}/proposals/{waiting['proposal_id']}/answer",
        headers=as_handler(),
        json={"decision": decision, "reason": reason},
    )
    assert response.status_code == 202, response.json()
    return waiting["proposal_id"]


def answer(decision: str, reason: str = "") -> None:
    """Review the waiting proposal as Dana does, then carry on as the agent does."""
    proposal_id = review(decision, reason)
    improver.carry_on(latest_round()["round_id"], proposal_id)


def test_a_whole_round(models, monkeypatch):
    spend_freely()
    worked = stand_in_dispatcher(monkeypatch, {1: 15, 2: 22})
    llm = stub(
        ("read_results", {}),
        ("propose_change", CHANGE),
        ("run_evaluation", {}),
        ("propose_recipe", RECIPE),
        final="The round is done.",
    )
    models(llm, llm, llm)
    start_round()
    round_ = latest_round()
    assert worked == ["v1 evaluation", "v1 held_out", "v1 held_out"]
    assert round_["stage"] == "awaiting_change"
    assert round_["proposals"][0]["instructions"] == CHANGE["instructions"]
    versions = client.get("/api/configuration/versions").json()
    assert len(versions) == 1  # nothing changes until it's approved

    answer("approve")
    round_ = latest_round()
    assert worked[3:] == ["v2 evaluation", "v2 held_out", "v2 held_out"]
    assert round_["version_tried"] == 2
    assert round_["kept"] is True
    # On Databricks every version runs on the one served model, so only accuracy
    # can improve; a change of model no longer makes a version cheaper
    assert round_["why"] == "accuracy improved by more than the noise"
    assert round_["stage"] == "awaiting_recipe"
    assert client.get("/api/configuration/current").json()["version"] == 2

    answer("approve")
    round_ = latest_round()
    assert round_["stage"] == "finished"
    recipes = client.get("/api/recipes").json()
    assert recipes[0]["recipe"] == RECIPE["recipe"]
    assert recipes[0]["current"] is True
    assert round_["cost"] > 0
    assert [p["status"] for p in round_["proposals"]] == ["adopted", "adopted"]
    assert llm.bound_with.get("parallel_tool_calls") is False


def test_a_rejection_reaches_the_improver_which_proposes_again(models, monkeypatch):
    spend_freely()
    stand_in_dispatcher(monkeypatch, {1: 15})
    second = {**CHANGE, "instructions": "A narrower change.", "reason": "Narrower"}
    llm = stub(
        ("read_results", {}),
        ("propose_change", CHANGE),
        ("propose_change", second),
    )
    models(llm, llm)
    start_round()
    answer("reject", "Too broad: keep the rules about documents")
    rejected = [m for m in llm.seen[-1] if isinstance(m, ToolMessage)]
    assert any("Too broad: keep the rules about documents" in m.text for m in rejected)
    round_ = latest_round()
    assert [p["status"] for p in round_["proposals"]] == ["rejected", "waiting"]
    assert round_["proposals"][1]["instructions"] == "A narrower change."
    assert len(client.get("/api/configuration/versions").json()) == 1


def test_a_proposal_outside_the_models_allowed_goes_back_to_the_improver(
    models, monkeypatch
):
    spend_freely()
    stand_in_dispatcher(monkeypatch, {1: 15})
    outside = {**CHANGE, "model": "some/other-model"}
    llm = stub(("propose_change", outside), ("propose_change", CHANGE))
    models(llm)
    start_round()
    round_ = latest_round()
    assert len(round_["proposals"]) == 1
    assert round_["proposals"][0]["model"] == "openai/gpt-oss-20b"
    refusal = next(m for m in llm.seen[-1] if isinstance(m, ToolMessage))
    assert "some/other-model at low isn't allowed" in refusal.text


def test_a_round_in_which_the_improver_proposes_nothing_finishes(models, monkeypatch):
    spend_freely()
    stand_in_dispatcher(monkeypatch, {1: 15})
    models(stub(("read_results", {}), final="Nothing to change."))
    start_round()
    round_ = latest_round()
    assert (round_["stage"], round_["version_tried"]) == ("finished", None)


def test_a_round_that_cant_afford_its_first_evaluations_stops(models, monkeypatch):
    stand_in_dispatcher(monkeypatch, {1: 15})
    llm = stub(("read_results", {}))
    models(llm)
    monkeypatch.setattr(
        improver_api,
        "create_round_evaluation",
        lambda *args: (_ for _ in ()).throw(api.Refused(409, "Refused: too costly")),
    )
    start_round()
    assert latest_round()["stage"] == "stopped"
    assert llm.seen == []


def test_a_stopped_round_makes_no_more_model_calls(models, monkeypatch):
    spend_freely()
    stand_in_dispatcher(monkeypatch, {1: 15})
    llm = stub(("read_results", {}), ("propose_change", CHANGE), ("run_evaluation", {}))
    models(llm, llm)
    start_round()
    round_ = latest_round()
    waiting = review("approve")
    client.post(f"/api/rounds/{round_['round_id']}/stop", headers=as_handler())
    calls = len(llm.seen)
    improver.carry_on(round_["round_id"], waiting)
    assert len(llm.seen) == calls
    assert latest_round()["stage"] == "stopped"
    assert client.get("/api/configuration/current").json()["version"] == 1


def test_an_answer_while_a_dispatch_runs_is_refused_and_nothing_recorded(
    models, monkeypatch
):
    spend_freely()
    stand_in_dispatcher(monkeypatch, {1: 15})
    models(stub(("propose_change", CHANGE)))
    start_round()
    round_ = latest_round()
    proposal = round_["proposals"][0]["proposal_id"]
    runs_helpers.new_dispatch()
    response = client.post(
        f"/api/rounds/{round_['round_id']}/proposals/{proposal}/answer",
        headers=as_handler(),
        json={"decision": "approve", "reason": ""},
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "Not now: a dispatch is running"
    assert latest_round()["proposals"][0]["status"] == "waiting"


def test_the_improvers_calls_are_capped_and_traced_in_the_rounds_session(
    models, monkeypatch
):
    built = {}

    def capture(**kwargs):
        built.update(kwargs)

    round_id = client.post("/api/rounds/start", headers=as_handler()).json()["round_id"]
    models(stub())
    monkeypatch.setattr(improver, "create_agent", capture)
    improver.build(round_id)
    limits = [m for m in built["middleware"] if isinstance(m, ModelCallLimitMiddleware)]
    assert [m.thread_limit for m in limits] == [improver.CALL_LIMIT]
    assert built["system_prompt"].startswith("# Improving the claim agent")
    assert "1. Call read_results" in built["system_prompt"]  # the round's recipe
    config = tracing.round_config("ROUND-1")
    assert config.get("metadata") == {"session": "round-ROUND-1"}
