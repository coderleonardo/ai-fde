import json
import time
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import grading, judge
from backend.db import engine
from backend.judge import decide as real_decide
from backend.main import app
from backend.tests import decisions, runs_helpers
from backend.tests.judge_stub import answer
from backend.tests.signin import as_both
from on_databricks import app_auth, workspace

client = TestClient(app, headers=as_both())


def evaluation(tiny: bool = True) -> dict:
    return runs_helpers.new_evaluation("evaluation", tiny, 5)


def decide(copy_id: str, decision: str = "decline") -> None:
    client.post(f"/api/claims/{copy_id}/start", json={"thread_id": "t1"})
    decisions.decide(
        client,
        copy_id,
        decision,
        0,
        "Declined under section 9.",
        "9. General exclusions",
    )


def finish(run_id: str) -> dict:
    client.post(f"/api/runs/{run_id}/finish")
    return client.get(f"/api/evaluations/{run_id}").json()


def test_the_score_is_the_letters_level_and_the_checks_are_yes_or_no(stub_judge):
    stub_judge.reply = answer("C", grounds=False, section=True)
    run = evaluation()
    first = run["claims"][0]["claim_id"]
    decide(first)
    scored = finish(run["run_id"])
    row = next(r for r in scored["rows"] if r["claim_id"] == first)
    assert (row["grade"], row["letter"]) == (1.0, "C")
    assert (row["same_grounds"], row["same_section"]) == (False, True)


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
    assert scored["measures"]["grade"] == pytest.approx((2.0 + 0) / 5)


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


def test_the_judge_costs_nothing_and_is_kept_apart_from_the_claim_agents(stub_judge):
    run = evaluation()
    for copy in run["claims"]:
        decide(copy["claim_id"])
    scored = finish(run["run_id"])
    assert scored["judge_cost"] == 0
    assert scored["measures"]["cost_per_claim"] == 0


@pytest.mark.parametrize(
    "reply", [answer("D"), json.JSONDecodeError("not JSON", "", 0)]
)
def test_an_answer_outside_the_rubric_leaves_the_claim_ungraded(stub_judge, reply):
    stub_judge.reply = reply
    run = evaluation()
    decide(run["claims"][0]["claim_id"])
    scored = finish(run["run_id"])
    assert all(r["grade"] is None for r in scored["rows"] if r["agent_decision"])


def test_grading_runs_in_parallel(stub_judge, monkeypatch):
    def slow(state: dict):
        time.sleep(0.2)
        return answer("B")

    monkeypatch.setattr(judge, "decide", slow)
    run = evaluation(tiny=False)
    monkeypatch.delenv("JUDGE_MODEL")  # nothing graded as the claims are decided
    for copy in run["claims"]:
        decide(copy["claim_id"])
    monkeypatch.setenv("JUDGE_MODEL", "system.ai.the-judge")
    began = time.monotonic()
    client.post(f"/api/runs/{run['run_id']}/finish")
    assert time.monotonic() - began < 2  # 25 claims at 0.2 seconds, 4 at a time


def test_a_copy_is_graded_as_soon_as_its_decided(stub_judge):
    run = evaluation()
    first = run["claims"][0]["claim_id"]
    decide(first)
    assert len(stub_judge.states) == 1
    running = client.get(f"/api/evaluations/{run['run_id']}").json()
    row = next(r for r in running["rows"] if r["claim_id"] == first)
    assert row["letter"] == "B"
    finish(run["run_id"])
    assert len(stub_judge.states) == 1  # not asked again when the run finishes


def test_a_copy_the_judge_missed_when_decided_is_graded_at_the_finish(stub_judge):
    run = evaluation()
    first = run["claims"][0]["claim_id"]
    stub_judge.reply = TimeoutError("The Gateway is busy")
    decide(first)
    stub_judge.reply = answer("A")
    scored = finish(run["run_id"])
    row = next(r for r in scored["rows"] if r["claim_id"] == first)
    assert row["letter"] == "A"


def test_a_claim_in_the_queue_isnt_graded(stub_judge):
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "t1"})
    decisions.decide(client, "CLM-1001", "decline", 0, "Declined.", "9. General")
    assert stub_judge.states == []


def test_a_grade_is_recorded_once(stub_judge):
    run = evaluation()
    first = run["claims"][0]["claim_id"]
    decide(first)
    with engine().begin() as db:
        pairs = [(SimpleNamespace(claim_id=first), None)]
        grading.record(db, run["run_id"], pairs, [judge.FAIL])
    scored = finish(run["run_id"])
    row = next(r for r in scored["rows"] if r["claim_id"] == first)
    assert row["letter"] == "B"  # the first grade, from when it was decided


def test_without_a_judge_model_nothing_is_graded(stub_judge, monkeypatch):
    monkeypatch.delenv("JUDGE_MODEL")
    run = evaluation()
    decide(run["claims"][0]["claim_id"])
    scored = finish(run["run_id"])
    assert stub_judge.states == []
    assert all(r["grade"] is None for r in scored["rows"])


class Host:
    host = "https://workspace.example"


class Client:
    config = Host()


def test_the_call_goes_once_to_the_ai_gateway_with_the_schema(monkeypatch):
    calls = []

    def post(url: str, **kwargs) -> httpx.Response:
        calls.append({"url": url, **kwargs})
        content = json.dumps(answer("A", grounds=True, section=True))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(judge.httpx, "post", post)
    monkeypatch.setattr(workspace, "client", Client)
    monkeypatch.setattr(app_auth, "headers", lambda: {"Authorization": "Bearer sp"})
    monkeypatch.setattr(judge, "decide", real_decide)
    result = judge.grade({"handler": {}, "agent": {}})
    assert (result.letter, result.score) == ("A", 3.0)
    assert (result.same_grounds, result.same_section, result.cost) == (1.0, 1.0, 0.0)
    (call,) = calls
    assert (
        call["url"] == "https://workspace.example/ai-gateway/mlflow/v1/chat/completions"
    )
    assert call["headers"] == {"Authorization": "Bearer sp"}
    body = call["json"]
    assert body["model"] == "system.ai.the-judge"
    assert body["temperature"] == 0
    schema = body["response_format"]["json_schema"]["schema"]
    assert schema["properties"]["grade"]["enum"] == ["F", "C", "B", "A"]
    assert "Grades:" in body["messages"][0]["content"]
    assert json.loads(body["messages"][1]["content"]) == {"handler": {}, "agent": {}}


def graded(content: dict) -> httpx.Response:
    body = {"choices": [{"message": {"content": json.dumps(content)}}]}
    return httpx.Response(200, json=body)


def busy(retry_after: str | None = None) -> httpx.Response:
    headers = {"Retry-After": retry_after} if retry_after else {}
    return httpx.Response(429, headers=headers)


@pytest.fixture
def gateway(monkeypatch) -> dict:
    """The AI Gateway's answers in turn, and the waits between tries, never slept."""
    seen: dict = {"answers": [], "waits": [], "calls": 0}

    def post(url: str, **kwargs) -> httpx.Response:
        seen["calls"] += 1
        answer = seen["answers"].pop(0)
        answer.request = httpx.Request("POST", url)
        return answer

    monkeypatch.setattr(judge.httpx, "post", post)
    monkeypatch.setattr(judge.time, "sleep", seen["waits"].append)
    monkeypatch.setattr(workspace, "client", Client)
    monkeypatch.setattr(app_auth, "headers", lambda: {})
    monkeypatch.setattr(judge, "decide", real_decide)
    return seen


def test_a_busy_gateway_is_tried_again_after_a_backoff(gateway):
    gateway["answers"] = [busy(), busy(), graded(answer("B"))]
    assert judge.grade({"handler": {}, "agent": {}}).letter == "B"
    assert gateway["waits"] == [1.0, 2.0]


def test_the_wait_is_the_gateways_retry_after_up_to_five_seconds(gateway):
    gateway["answers"] = [busy("3"), busy("60"), graded(answer("A"))]
    judge.grade({"handler": {}, "agent": {}})
    assert gateway["waits"] == [3.0, 5.0]


def test_a_gateway_still_busy_after_four_tries_raises(gateway):
    gateway["answers"] = [busy(), busy(), busy(), busy()]
    with pytest.raises(httpx.HTTPStatusError):
        judge.grade({"handler": {}, "agent": {}})
    assert (gateway["calls"], gateway["waits"]) == (4, [1.0, 2.0, 4.0])


def test_a_refused_request_isnt_tried_again(gateway):
    gateway["answers"] = [httpx.Response(400)]
    with pytest.raises(httpx.HTTPStatusError):
        judge.grade({"handler": {}, "agent": {}})
    assert gateway["calls"] == 1
