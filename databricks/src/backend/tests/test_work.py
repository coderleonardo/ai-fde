from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from backend import agent_service, main, work
from backend.agent_runtime import AgentNotTaken
from backend.db import engine
from backend.tables import proposals, rounds, runs
from backend.tests import runs_helpers
from backend.tests.rounds_helpers import VERSION_1, new_round
from backend.tests.signin import as_both, as_handler

client = TestClient(main.app, headers=as_both())
SIX_MINUTES_AGO = (datetime.now(UTC) - timedelta(minutes=6)).isoformat()


def dispatch():
    return client.post("/api/dispatches", headers=as_handler(), json={"concurrency": 1})


def evaluation():
    body = {"concurrency": 1, "eval_set": "evaluation", "tiny": True}
    return client.post("/api/evaluations", headers=as_handler(), json=body)


def start_round():
    return client.post("/api/rounds/start", headers=as_handler())


def run(run_id: str) -> dict:
    return client.get(f"/api/runs/{run_id}").json()


def round_(round_id: str) -> dict:
    return client.get(f"/api/rounds/{round_id}").json()


def gone_quiet(table, key, value) -> None:
    """Make some work look as if the agent last spoke of it six minutes ago."""
    with engine().begin() as db:
        db.execute(
            update(table)
            .where(key == value)
            .values(started_at=SIX_MINUTES_AGO, heard_at=SIX_MINUTES_AGO)
        )


def propose(round_id: str) -> int:
    """Put a change to a handler, as the improver does, so the round waits."""
    change = {
        "instructions": "x",
        "model": VERSION_1["model"],
        "reasoning_effort": VERSION_1["reasoning_effort"],
        "reason": "r",
    }
    after = client.post(f"/api/rounds/{round_id}/changes", json=change).json()
    return after["proposals"][-1]["proposal_id"]


@pytest.mark.parametrize(
    ("first", "refusal"),
    [
        (dispatch, "Not now: a dispatch is running"),
        (evaluation, "Not now: an evaluation is running"),
        (start_round, "Not now: round 1 of the improver is working"),
    ],
)
@pytest.mark.parametrize("second", [dispatch, evaluation])
def test_a_second_start_is_refused_while_work_is_going(first, refusal, second):
    assert first().status_code == 202
    response = second()
    assert response.status_code == 409
    assert response.json()["detail"] == refusal


def test_a_round_waiting_for_a_review_lets_a_dispatch_start():
    round_id = new_round()["round_id"]
    propose(round_id)
    assert dispatch().status_code == 202


def test_a_review_waits_for_a_dispatch_to_end(agent_calls):
    round_id = new_round()["round_id"]
    proposal_id = propose(round_id)
    run_id = dispatch().json()["run_id"]
    answer = f"/api/rounds/{round_id}/proposals/{proposal_id}/answer"
    approve = {"decision": "approve", "reason": ""}
    refused = client.post(answer, headers=as_handler(), json=approve)
    assert refused.status_code == 409
    assert round_(round_id)["proposals"][0]["status"] == "waiting"
    runs_helpers.finish(run_id)
    assert client.post(answer, headers=as_handler(), json=approve).status_code == 202


def test_two_starts_at_the_same_moment_make_one_run(monkeypatch):
    both_here = Barrier(2)
    real_starting = work.starting

    def side_by_side(db):
        both_here.wait(5)
        real_starting(db)

    monkeypatch.setattr(main.runs.work, "starting", side_by_side)
    with ThreadPoolExecutor(2) as pool:
        answers = sorted(r.status_code for r in pool.map(lambda _: dispatch(), [1, 2]))
    assert answers == [202, 409]
    with engine().connect() as db:
        assert db.scalar(select(func.count()).select_from(runs)) == 1


def test_a_start_after_a_run_went_quiet_stops_it_and_goes_ahead():
    quiet_id = dispatch().json()["run_id"]
    gone_quiet(runs, runs.c.run_id, quiet_id)
    assert dispatch().status_code == 202
    stopped = run(quiet_id)
    assert (stopped["status"], stopped["stop_reason"]) == (
        "stopped",
        "The agent stopped answering",
    )


def test_a_run_the_agent_still_speaks_of_isnt_quiet():
    run_id = dispatch().json()["run_id"]
    gone_quiet(runs, runs.c.run_id, run_id)
    client.post(f"/api/runs/{run_id}/heartbeat")
    assert dispatch().status_code == 409
    assert run(run_id)["status"] == "running"


def test_a_round_that_went_quiet_is_stopped_with_its_evaluation():
    round_id = new_round()["round_id"]
    evaluation_run = client.post(
        f"/api/rounds/{round_id}/evaluations",
        json={"eval_set": "evaluation", **VERSION_1},
    ).json()
    gone_quiet(rounds, rounds.c.round_id, round_id)
    assert dispatch().status_code == 202
    stopped = round_(round_id)
    assert (stopped["stage"], stopped["stop_reason"]) == (
        "stopped",
        "The agent stopped answering",
    )
    assert run(evaluation_run["run_id"])["status"] == "stopped"


def test_a_rounds_quiet_clock_starts_again_at_its_review():
    round_id = new_round()["round_id"]
    proposal_id = propose(round_id)
    gone_quiet(rounds, rounds.c.round_id, round_id)
    answer = f"/api/rounds/{round_id}/proposals/{proposal_id}/answer"
    client.post(
        answer, headers=as_handler(), json={"decision": "approve", "reason": ""}
    )
    assert dispatch().status_code == 409
    assert round_(round_id)["stage"] == "improving"


def test_the_app_never_stops_a_rounds_evaluation_on_its_own():
    round_id = new_round()["round_id"]
    evaluation_run = client.post(
        f"/api/rounds/{round_id}/evaluations",
        json={"eval_set": "evaluation", **VERSION_1},
    ).json()
    gone_quiet(runs, runs.c.run_id, evaluation_run["run_id"])
    assert dispatch().status_code == 409  # the round is still working
    assert run(evaluation_run["run_id"])["status"] == "running"


def test_a_round_the_agent_didnt_take_is_stopped(monkeypatch):
    def not_taken(payload: dict) -> dict:
        raise AgentNotTaken("Connection refused")

    monkeypatch.setattr(agent_service, "invoke", not_taken)
    response = start_round()
    assert response.status_code == 503
    [only] = client.get("/api/rounds").json()
    assert only["stage"] == "stopped"
    assert only["stop_reason"] == "The agent didn't take it: Connection refused"


def test_a_review_the_agent_didnt_take_is_cleared(monkeypatch):
    round_id = new_round()["round_id"]
    proposal_id = propose(round_id)

    def not_taken(payload: dict) -> dict:
        raise AgentNotTaken("Connection refused")

    monkeypatch.setattr(agent_service, "invoke", not_taken)
    answer = f"/api/rounds/{round_id}/proposals/{proposal_id}/answer"
    response = client.post(
        answer, headers=as_handler(), json={"decision": "reject", "reason": "No"}
    )
    assert response.status_code == 503
    waiting = round_(round_id)
    assert waiting["stage"] == "awaiting_change"
    proposal = waiting["proposals"][0]
    assert (proposal["status"], proposal["decided_by"], proposal["rejection"]) == (
        "waiting",
        None,
        None,
    )
    with engine().connect() as db:
        decided = db.scalar(
            select(proposals.c.decided_at).where(proposals.c.proposal_id == proposal_id)
        )
    assert decided is None


def test_a_round_the_agent_failed_on_stops_with_its_evaluation():
    round_id = new_round()["round_id"]
    evaluation_run = client.post(
        f"/api/rounds/{round_id}/evaluations",
        json={"eval_set": "evaluation", **VERSION_1},
    ).json()
    client.post(f"/api/rounds/{round_id}/fail", json={"error": "It broke"})
    assert round_(round_id)["stop_reason"] == "It broke"
    assert run(evaluation_run["run_id"])["status"] == "stopped"
