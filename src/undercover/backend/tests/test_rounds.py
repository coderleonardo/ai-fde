import json

import pytest
from backend import agent_service
from backend.db import engine
from backend.main import app
from backend.spending import estimate
from backend.tests.rounds_helpers import (
    VERSION_1,
    client,
    first_evaluations,
    labels,
    new_round,
    play,
    try_version,
)
from backend.tests.signin import MARCUS, as_agent, as_handler
from fastapi.testclient import TestClient


def version(number: int) -> dict:
    return {**VERSION_1, "config_version": number}


def current() -> int:
    return client.get("/api/configuration/current").json()["version"]


def test_a_round_needs_version_1s_first_evaluations_once():
    round_ = new_round()
    needed = client.get(f"/api/rounds/{round_['round_id']}/first-evaluations").json()
    assert needed == ["evaluation", "held_out", "held_out"]
    play(round_["round_id"], "evaluation")
    play(round_["round_id"], "held_out")
    needed = client.get(f"/api/rounds/{round_['round_id']}/first-evaluations").json()
    assert needed == ["held_out"]


def test_a_versions_scores_count_only_the_whole_set_evaluations_of_rounds():
    round_ = new_round()
    round_id = round_["round_id"]
    play(round_id, "held_out", right=20)  # 80% accuracy
    play(round_id, "held_out", right=10)  # 40%
    # An evaluation on the Scoreboard doesn't count, nor does a tiny one
    scoreboard = client.post(
        "/api/runs/evaluations",
        json={"concurrency": 5, **VERSION_1, "eval_set": "held_out", "tiny": True},
    ).json()
    client.post(f"/api/runs/{scoreboard['run_id']}/finish")
    results = client.get(f"/api/rounds/{round_id}/results").json()
    held_out = results["scores"]["held_out_set"]
    assert held_out["runs"] == 2
    assert held_out["accuracy"] == pytest.approx(0.6)  # (0.8 + 0.4) / 2
    assert held_out["grade"] == pytest.approx(2.1)  # the stub judge's B
    assert results["scores"]["evaluation_set"] is None


def test_the_improvers_view_holds_nothing_of_the_held_out_set_but_its_scores():
    round_id = new_round()["round_id"]
    first_evaluations(round_id, right=20)
    results = client.get(f"/api/rounds/{round_id}/results").json()
    wrong = results["evaluation_set"]["wrong"]
    assert len(wrong) == 5
    assert all(w["handler"]["reason"] and w["handler"]["reference"] for w in wrong)
    assert all(w["claim"].startswith("CLM-10") for w in wrong)
    assert len(results["evaluation_set"]["explained_least_well"]) == 5
    assert results["scores"]["held_out_set"]["runs"] == 2
    view = json.dumps(results)
    held_out = labels("held_out")
    assert held_out  # the held-out set exists, yet nothing of it is in the view
    assert not [claim_id for claim_id in held_out if claim_id in view]
    for field in ("objectives_on_the_held_out_set", "noise", "tolerance", "rule"):
        assert results[field]
    assert 0 < results["spending_left"] < 100


def test_an_evaluation_likely_to_go_over_the_limit_is_refused():
    round_id = new_round(spending_limit=0.5)["round_id"]
    # 25 claims at 10,000 tokens in, at $0.80 a million: $0.008 a claim, with the
    # judge's $0.00002: $0.2005 a run
    play(round_id, "held_out")
    allowed = client.post(
        f"/api/rounds/{round_id}/evaluations",
        json={"eval_set": "held_out", **VERSION_1},
    )
    assert allowed.status_code == 200  # likely $0.2005, and $0.2995 is left
    client.post(f"/api/runs/{allowed.json()['run_id']}/finish")
    play(round_id, "held_out")  # $0.401 spent, $0.099 left
    refused = client.post(
        f"/api/rounds/{round_id}/evaluations",
        json={"eval_set": "held_out", **VERSION_1},
    )
    assert refused.status_code == 409
    assert refused.json()["detail"] == (
        "Refused: the evaluation could cost about $0.20 and $0.10 of the round's "
        "limit is left"
    )


def test_once_the_limit_is_spent_no_claim_starts_and_the_run_shows_stopped():
    round_id = new_round(spending_limit=0.5)["round_id"]
    created = client.post(
        f"/api/rounds/{round_id}/evaluations",
        json={"eval_set": "held_out", **VERSION_1},
    ).json()
    first = created["claims"][0]["claim_id"]
    client.post(f"/api/runs/{created['run_id']}/claims/{first}")
    # One call of 700,000 tokens at $0.80 a million spends $0.56 of the $0.50
    client.post(
        f"/api/claims/{first}/usage",
        json={
            "run_id": created["run_id"],
            "model": "qwen/qwen3.8-27b",
            "input_tokens": 700_000,
            "output_tokens": 0,
        },
    )
    second = created["claims"][1]["claim_id"]
    refused = client.post(f"/api/runs/{created['run_id']}/claims/{second}")
    assert refused.status_code == 409
    assert refused.json()["detail"] == "The round has spent its limit"
    finished = client.post(f"/api/runs/{created['run_id']}/finish").json()
    assert finished["status"] == "stopped"


def test_a_version_better_on_the_held_out_set_is_kept():
    round_id = new_round()["round_id"]
    first_evaluations(round_id, right=15)  # version 1: 60% on the held-out set
    tried = try_version(round_id, version(2))
    assert tried == 2
    assert current() == 1  # nothing changes until the verdict
    for eval_set in ("evaluation", "held_out", "held_out"):
        play(round_id, eval_set, version(2), right=20)  # 80%
    verdict = client.post(f"/api/rounds/{round_id}/verdict").json()
    assert (verdict["kept"], verdict["why"]) == (
        True,
        "accuracy improved by more than the noise",
    )
    assert verdict["held_out_before"]["accuracy"] == pytest.approx(0.6)
    assert verdict["held_out_after"]["accuracy"] == pytest.approx(0.8)
    assert current() == 2


def test_a_version_no_better_than_the_noise_is_rolled_back():
    round_id = new_round()["round_id"]
    first_evaluations(round_id, right=15)
    try_version(round_id, version(2))
    for eval_set in ("evaluation", "held_out", "held_out"):
        play(round_id, eval_set, version(2), right=17)  # 68%: up 8 points, noise 10
    verdict = client.post(f"/api/rounds/{round_id}/verdict").json()
    assert verdict["kept"] is False
    assert verdict["why"] == "no measure improved by more than the noise"
    assert current() == 1


def test_a_version_whose_evaluations_were_stopped_is_rolled_back():
    round_id = new_round()["round_id"]
    first_evaluations(round_id, right=15)
    try_version(round_id, version(2))
    play(round_id, "held_out", version(2), right=25)
    verdict = client.post(f"/api/rounds/{round_id}/verdict").json()
    assert verdict["kept"] is False
    assert verdict["why"] == "its evaluations were stopped or couldn't be afforded"


def test_a_proposal_changes_nothing_until_it_is_approved_and_saved():
    round_id = new_round()["round_id"]
    versions = len(client.get("/api/configuration/versions").json())
    change = {
        "instructions": "New.",
        "model": "openai/gpt-oss-20b",
        "reasoning_effort": "low",
        "reason": "Cheaper",
    }
    waiting = client.post(f"/api/rounds/{round_id}/changes", json=change).json()
    assert waiting["stage"] == "awaiting_change"
    assert waiting["proposals"][0]["status"] == "waiting"
    assert len(client.get("/api/configuration/versions").json()) == versions
    assert client.post(f"/api/rounds/{round_id}/adopt/change").status_code == 409


def test_a_rejection_records_who_and_why():
    round_id = new_round()["round_id"]
    change = {
        "instructions": "x",
        **{k: VERSION_1[k] for k in ("model", "reasoning_effort")},
        "reason": "r",
    }
    proposal = client.post(f"/api/rounds/{round_id}/changes", json=change).json()
    pid = proposal["proposals"][0]["proposal_id"]
    after = client.post(
        f"/api/rounds/{round_id}/proposals/{pid}/decision",
        json={"decision": "reject", "handler_id": "HND-01", "reason": "Too broad"},
    ).json()
    rejected = after["proposals"][0]
    assert (rejected["status"], rejected["decided_by"], rejected["rejection"]) == (
        "rejected",
        "Dana Whitfield",
        "Too broad",
    )
    assert after["stage"] == "improving"


def test_a_proposal_outside_the_models_allowed_is_refused():
    round_id = new_round()["round_id"]
    change = {
        "instructions": "x",
        "model": "openai/gpt-oss-20b",
        "reasoning_effort": "default",
        "reason": "r",
    }
    response = client.post(f"/api/rounds/{round_id}/changes", json=change)
    assert response.status_code == 422


def test_a_stopped_round_keeps_the_version_and_refuses_anything_more(agent_calls):
    round_id = new_round()["round_id"]
    first_evaluations(round_id, right=15)
    try_version(round_id, version(2))
    stopped = client.post(f"/api/rounds/{round_id}/stop", headers=as_handler())
    assert stopped.json()["stage"] == "stopped"
    assert stopped.json()["stopped_by"] == "Dana Whitfield"
    assert agent_calls == []
    assert current() == 1
    assert client.post(f"/api/rounds/{round_id}/verdict").status_code == 409
    stage = client.post(
        f"/api/rounds/{round_id}/stage", json={"stage": "improving", "progress": 0}
    )
    assert stage.status_code == 409


def test_a_round_keeps_its_settings_when_they_change():
    round_ = new_round(spending_limit=0.5)
    settings = client.get("/api/settings").json()
    client.put(
        "/api/settings",
        headers=as_handler(),
        json={**settings, "round_spending_limit": 9},
    )
    kept = client.get(f"/api/rounds/{round_['round_id']}").json()
    assert kept["settings"]["round_spending_limit"] == 0.5


def test_only_one_round_is_open_at_a_time():
    new_round()
    response = client.post(
        "/api/rounds", json={"thread_id": "t", "started_by": "HND-01"}
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "Round 1 is still open"


def test_a_restart_stops_open_rounds_but_not_one_waiting_for_a_handler():
    working = new_round()["round_id"]
    client.post(
        f"/api/rounds/{working}/stage", json={"stage": "finished", "progress": 0}
    )
    waiting = new_round()["round_id"]
    change = {
        "instructions": "x",
        **{k: VERSION_1[k] for k in ("model", "reasoning_effort")},
        "reason": "r",
    }
    client.post(f"/api/rounds/{waiting}/changes", json=change)
    assert client.post("/api/rounds/stop-open").json() == []
    assert client.get(f"/api/rounds/{waiting}").json()["stage"] == "awaiting_change"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/api/rounds/start"),
        ("post", "/api/rounds/ROUND-1/stop"),
        ("post", "/api/rounds/ROUND-1/proposals/1/answer"),
    ],
)
def test_only_a_senior_handler_starts_stops_or_answers(method, path, agent_calls):
    body = {"decision": "approve", "reason": ""}
    key_only = TestClient(app, headers=as_agent())
    assert getattr(key_only, method)(path, json=body).status_code == 401
    refused = getattr(client, method)(path, json=body, headers=as_handler(MARCUS))
    assert refused.status_code == 403
    assert (
        "Marcus Oyelaran can't sign off payouts over the limit"
        in refused.json()["detail"]
    )
    assert agent_calls == []


def test_starting_and_answering_hand_the_handler_to_the_agent(monkeypatch):
    made = []
    monkeypatch.setattr(agent_service, "start", made.append)
    assert client.post("/api/rounds/start", headers=as_handler()).status_code == 202
    round_id = new_round()["round_id"]
    change = {
        "instructions": "x",
        **{k: VERSION_1[k] for k in ("model", "reasoning_effort")},
        "reason": "r",
    }
    pid = client.post(f"/api/rounds/{round_id}/changes", json=change).json()[
        "proposals"
    ][0]["proposal_id"]
    answer = {"decision": "reject", "reason": "Too broad"}
    response = client.post(
        f"/api/rounds/{round_id}/proposals/{pid}/answer",
        json=answer,
        headers=as_handler(),
    )
    assert response.status_code == 202
    assert made == [
        {"operation": "start_round", "handler_id": "HND-01"},
        {
            "operation": "answer_proposal",
            "round_id": round_id,
            "proposal_id": pid,
            **answer,
            "handler_id": "HND-01",
        },
    ]
    no_reason = {"decision": "reject", "reason": " "}
    response = client.post(
        f"/api/rounds/{round_id}/proposals/{pid}/answer",
        json=no_reason,
        headers=as_handler(),
    )
    assert response.status_code == 422


def test_the_improvers_calls_are_priced_and_count_against_its_limit():
    round_id = new_round(spending_limit=0.5)["round_id"]
    after = client.post(
        f"/api/rounds/{round_id}/usage",
        json={
            "model": "openai/gpt-oss-120b",
            "input_tokens": 1_000_000,
            "output_tokens": 0,
        },
    ).json()
    assert after["cost"] == pytest.approx(0.15)
    assert after["spending_left"] == pytest.approx(0.35)


def test_an_untried_models_estimate_scales_by_the_larger_price_ratio():
    round_id = new_round()["round_id"]
    play(round_id, "held_out")  # Qwen: $0.008 a claim, and $0.00002 for the judge
    with engine().connect() as db:
        per_claim = 0.008 + 0.00002
        assert estimate(db, "qwen/qwen3.8-27b", 25, "qwen/qwen3.8-27b") == (
            pytest.approx(25 * per_claim)
        )
        # GPT-OSS 120B is $0.15/$0.60 against Qwen's $0.80/$4.00: the larger ratio is
        # 0.15 / 0.80 = 0.1875 (0.60 / 4.00 is 0.15)
        assert estimate(db, "openai/gpt-oss-120b", 25, "qwen/qwen3.8-27b") == (
            pytest.approx(25 * per_claim * 0.1875)
        )


def test_a_proposals_diff_and_each_versions_scores_for_the_dashboard():
    round_id = new_round()["round_id"]
    first_evaluations(round_id, right=15)
    current_text = client.get("/api/configuration/current").json()["instructions"]
    change = {
        "instructions": current_text.replace("Never accuse", "Never, ever, accuse"),
        "model": "openai/gpt-oss-20b",
        "reasoning_effort": "low",
        "reason": "r",
    }
    proposal = client.post(f"/api/rounds/{round_id}/changes", json=change).json()
    pid = proposal["proposals"][0]["proposal_id"]
    shown = client.get(f"/api/rounds/{round_id}/proposals/{pid}/diff").json()
    assert (shown["before_model"], shown["after_model"]) == (
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-20b",
    )
    assert {"added", "removed"} <= {line["kind"] for line in shown["lines"]}
    recipe = client.post(
        f"/api/rounds/{round_id}/recipes", json={"recipe": "1. Read.", "reason": "r"}
    ).json()
    recipe_pid = recipe["proposals"][-1]["proposal_id"]
    recipe_diff = client.get(f"/api/rounds/{round_id}/proposals/{recipe_pid}/diff")
    assert recipe_diff.json()["kind"] == "recipe"
    assert client.get(f"/api/rounds/{round_id}/proposals/99/diff").status_code == 404
    (first,) = client.get("/api/configuration/versions").json()
    assert first["held_out"]["runs"] == 2
    assert first["held_out"]["accuracy"] == pytest.approx(0.6)
    assert first["evaluation"]["runs"] == 1
