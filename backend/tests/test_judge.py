import time

import pytest
from fastapi.testclient import TestClient

from backend import judge
from backend.judge import decide as real_decide
from backend.main import app
from backend.tests.judge_stub import response
from backend.tests.signin import as_both

client = TestClient(app, headers=as_both())


def evaluation(tiny: bool = True) -> dict:
    created = client.post(
        "/api/runs/evaluations",
        json={
            "concurrency": 5,
            "config_version": 1,
            "model": "qwen/qwen3.8-27b",
            "reasoning_effort": "default",
            "eval_set": "evaluation",
            "tiny": tiny,
        },
    )
    return created.json()


def decide(copy_id: str, decision: str = "decline") -> None:
    client.post(f"/api/claims/{copy_id}/start", json={"thread_id": "t1"})
    client.post(
        f"/api/claims/{copy_id}/decision",
        json={
            "decision": decision,
            "payout": 0,
            "reasons": "Declined under section 9.",
            "policy_section": "9. General exclusions",
        },
    )


def finish(run_id: str) -> dict:
    client.post(f"/api/runs/{run_id}/finish")
    return client.get(f"/api/evaluations/{run_id}").json()


def test_the_letter_is_the_most_likely_level_not_the_score_rounded(stub_judge):
    # A score of 1.6 rounds to B, but C (level 1) is the most likely
    stub_judge.reply = response({"0": 0.3, "1": 0.4, "2": 0.1, "3": 0.2}, score=1.6)
    run = evaluation()
    first = run["claims"][0]["claim_id"]
    decide(first)
    scored = finish(run["run_id"])
    row = next(r for r in scored["rows"] if r["claim_id"] == first)
    assert (row["grade"], row["letter"]) == (1.6, "C")
    assert (row["same_grounds"], row["same_section"]) == (True, True)


def test_an_undecided_claim_is_an_f_without_asking_the_judge(stub_judge):
    run = evaluation()
    decided = run["claims"][0]["claim_id"]
    decide(decided)
    scored = finish(run["run_id"])
    assert len(stub_judge.states) == 1
    undecided = [r for r in scored["rows"] if r["agent_decision"] is None]
    assert len(undecided) == 4
    assert all((r["grade"], r["letter"]) == (0.0, "F") for r in undecided)
    assert all(r["same_grounds"] is False for r in undecided)
    assert scored["measures"]["grade"] == pytest.approx((2.1 + 0) / 5)


def test_a_claim_the_judge_couldnt_grade_is_left_out_of_the_average(stub_judge):
    stub_judge.reply = TimeoutError("The judge took too long")
    run = evaluation()
    for copy in run["claims"]:
        decide(copy["claim_id"])
    scored = finish(run["run_id"])
    assert all(r["grade"] is None and r["letter"] is None for r in scored["rows"])
    assert scored["measures"]["grade"] is None
    assert scored["status"] == "finished"


def test_the_judge_sees_both_answers_and_nothing_else(stub_judge):
    run = evaluation()
    copy = run["claims"][0]
    decide(copy["claim_id"])
    finish(run["run_id"])
    (state,) = stub_judge.states
    assert set(state) == {"handler", "agent"}
    assert set(state["handler"]) == {"decision", "reason", "reference"}
    assert state["agent"] == {
        "decision": "decline",
        "rationale": "Declined under section 9.",
        "section": "9. General exclusions",
    }
    assert state["handler"]["reason"]


def test_the_judges_cost_is_kept_apart_from_the_claim_agents(stub_judge):
    stub_judge.reply = response({"0": 0, "1": 0, "2": 1, "3": 0}, score=2, cost=0.001)
    run = evaluation()
    for copy in run["claims"]:
        decide(copy["claim_id"])
    scored = finish(run["run_id"])
    assert scored["judge_cost"] == pytest.approx(0.005)
    assert scored["measures"]["cost_per_claim"] == 0


def test_grading_runs_in_parallel(stub_judge, monkeypatch):
    def slow(state: dict):
        time.sleep(0.2)
        return response({"0": 0, "1": 0, "2": 1, "3": 0}, score=2)

    monkeypatch.setattr(judge, "decide", slow)
    run = evaluation(tiny=False)
    for copy in run["claims"]:
        decide(copy["claim_id"])
    began = time.monotonic()
    client.post(f"/api/runs/{run['run_id']}/finish")
    assert time.monotonic() - began < 2  # 25 claims at 0.2 seconds each, at once


def test_on_the_free_route_the_judge_isnt_called(stub_judge, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    run = evaluation()
    decide(run["claims"][0]["claim_id"])
    scored = finish(run["run_id"])
    assert stub_judge.states == []
    assert all(r["grade"] is None for r in scored["rows"])


def test_the_call_goes_once_to_the_address_with_no_retries(monkeypatch):
    calls = []

    class Decisions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return response({"0": 0, "1": 0, "2": 0, "3": 1}, score=3)

    class Client:
        def __init__(self, api_key: str):
            self.alpha = type("Alpha", (), {"decisions": Decisions()})()

    monkeypatch.setattr(judge, "OpenRouter", Client)
    monkeypatch.setattr(judge, "decide", real_decide)
    monkeypatch.setenv("OPENROUTER_URL", "http://127.0.0.1:8005")
    result = judge.grade({"handler": {}, "agent": {}})
    assert result.letter == "A"
    (call,) = calls
    assert call["model"] == "typesafe/jev-1.13"
    assert call["server_url"] == "http://127.0.0.1:8005"
    assert call["timeout_ms"] == 10_000
    assert call["retries"] is None
    assert set(call["questions"]) == {"grade", "same_grounds", "same_section"}
