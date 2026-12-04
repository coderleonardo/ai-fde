import time
from threading import Lock

import pytest
from fastapi.testclient import TestClient
from langchain_core.exceptions import ModelRateLimitError
from langchain_core.messages import ToolMessage
from langgraph.types import RetryPolicy

from agent import api, claims, dispatcher, harness
from agent.tests.stubs import (
    LimitedModel,
    approval,
    carry_on_in_progress,
    decision,
    stub,
)
from backend.main import app
from backend.tests import runs_helpers
from backend.tests.decisions import decide
from backend.tests.signin import as_both

SETTINGS = {
    "config_version": 1,
    "model": "qwen/qwen3.8-27b",
    "reasoning_effort": "default",
}

client = TestClient(app, headers=as_both())


def get(claim_id: str) -> dict:
    return client.get(f"/api/claims/{claim_id}").json()


def steps(claim_id: str) -> list[str]:
    return [s["text"] for s in client.get(f"/api/claims/{claim_id}/steps").json()]


def decline(claim_id: str, thread_id: str = "t0") -> None:
    """Decide a claim through the API, as a claim agent would."""
    client.post(f"/api/claims/{claim_id}/start", json={"thread_id": thread_id})
    decide(client, claim_id, "decline", 0, section="9. General exclusions")


def queue_order() -> list[str]:
    return claims.to_dispatch(api.list_claims())


def leave_waiting(*kept: str) -> None:
    """Decide every claim but the ones kept, so a dispatch works only those."""
    for claim_id in queue_order():
        if claim_id not in kept:
            decline(claim_id)


def new_dispatch(concurrency: int) -> str:
    return runs_helpers.new_dispatch(concurrency)["run_id"]


def test_never_more_than_n_claims_are_worked_at_once(monkeypatch):
    active, most, worked = [0], [0], []
    lock = Lock()

    def stand_in(claim_id: str, run_id: str) -> str:
        with lock:
            active[0] += 1
            most[0] = max(most[0], active[0])
        time.sleep(0.05)
        with lock:
            active[0] -= 1
            worked.append(claim_id)
        decline(claim_id)
        return f"{claim_id}: decline, $0.00."

    monkeypatch.setattr(harness, "work_in_run", stand_in)
    dispatcher.dispatch(new_dispatch(3), 3)
    assert most[0] == 3
    assert len(worked) == 26
    assert all(c["status"] == "decided" for c in api.list_claims())


def test_a_dispatch_takes_claims_in_progress_sent_back_and_waiting_oldest_first():
    def summary(claim_id: str, status: str, on: str, held: bool = False) -> dict:
        return {
            "claim_id": claim_id,
            "status": status,
            "submitted_on": on,
            "held_by_resume": held,
        }

    summaries = [
        summary("C-3", "waiting", "2026-07-03"),
        summary("C-1", "in_progress", "2026-07-01"),
        summary("C-2", "awaiting_signoff", "2026-06-01"),
        summary("C-4", "decided", "2026-06-01"),
        summary("C-0", "waiting", "2026-07-01"),
        summary("C-5", "sent_back", "2026-07-02"),
        summary("C-6", "in_progress", "2026-06-01", held=True),
    ]
    assert claims.to_dispatch(summaries) == ["C-0", "C-1", "C-5", "C-3"]


def test_a_rate_limit_carries_the_claim_on_as_the_same_attempt(models):
    claim_id = queue_order()[0]
    leave_waiting(claim_id)
    llm = LimitedModel(
        messages=iter(stub(("get_claim", {}), decision("decline", 0)).messages),
        limited=4,
    )
    models(llm, llm)
    run_id = new_dispatch(1)
    dispatcher.dispatch(run_id, 1)
    claim = get(claim_id)
    assert claim["decision"] == "decline"
    assert claim["failures"] == 0
    last = llm.seen[-1]
    assert [m.name for m in last if isinstance(m, ToolMessage)] == ["get_claim"]
    run = api.get_run(run_id)
    assert [c["claim_id"] for c in run["claims"]] == [claim_id]


def test_a_claim_still_rate_limited_stays_in_progress_and_the_dispatch_goes_on(
    models,
):
    first, second = queue_order()[:2]
    leave_waiting(first, second)
    llm = LimitedModel(messages=iter(stub(("get_claim", {})).messages), limited=99)
    models(llm, llm, llm, stub(decision("decline", 0)))
    dispatcher.dispatch(new_dispatch(1), 1)
    stuck = get(first)
    assert stuck["status"] == "in_progress"
    assert stuck["failures"] == 0
    assert steps(first)[-1].startswith(
        "Left for the next dispatch: ModelRateLimitError"
    )
    assert get(second)["decision"] == "decline"


def test_a_claim_that_fails_is_tried_once_more_in_the_same_dispatch(models):
    claim_id = queue_order()[0]
    leave_waiting(claim_id)
    models(stub(("get_claim", {})), stub(decision("decline", 0)))
    dispatcher.dispatch(new_dispatch(2), 2)
    claim = get(claim_id)
    assert claim["decision"] == "decline"
    assert claim["failures"] == 1


def test_a_claim_that_fails_twice_is_left_for_a_handler(models):
    claim_id = queue_order()[0]
    leave_waiting(claim_id)
    models(stub(("get_claim", {})), stub(("get_claim", {})))
    dispatcher.dispatch(new_dispatch(2), 2)
    claim = get(claim_id)
    assert claim["decision"] == "refer"
    assert claim["failures"] == 2
    run = client.get("/api/dispatches/latest").json()
    assert [c["claim_id"] for c in run["summary"]["left_for_handler"]] == [claim_id]


def test_the_retries_wait_out_only_the_providers_limits(monkeypatch):
    claim_id = queue_order()[0]
    leave_waiting(claim_id)
    tries = []

    def limited(claim_id: str, run_id: str) -> str:
        tries.append(claim_id)
        raise ModelRateLimitError("429 Too Many Requests")

    monkeypatch.setattr(harness, "work_in_run", limited)
    first = new_dispatch(1)
    dispatcher.dispatch(first, 1)
    runs_helpers.finish(first)
    assert len(tries) == dispatcher.RETRY_ATTEMPTS
    assert steps(claim_id) == [
        "Left for the next dispatch: ModelRateLimitError: 429 Too Many Requests"
    ]

    tries.clear()

    def broken(claim_id: str, run_id: str) -> str:
        tries.append(claim_id)
        raise RuntimeError("Something else")

    monkeypatch.setattr(harness, "work_in_run", broken)
    dispatcher.dispatch(new_dispatch(1), 1)
    assert len(tries) == 1


def test_a_claim_the_service_is_resuming_is_skipped(monkeypatch):
    claim_id = queue_order()[0]
    client.post(f"/api/claims/{claim_id}/start", json={"thread_id": "t1"})
    monkeypatch.setattr(harness, "working", {claim_id})
    run_id = new_dispatch(1)
    assert harness.work_in_run(claim_id, run_id) == f"{claim_id}: already being worked."
    assert get(claim_id)["status"] == "in_progress"


def test_a_dispatch_carries_on_a_claim_stopped_partway(models):
    claim_id = queue_order()[0]
    leave_waiting(claim_id)
    client.post(f"/api/claims/{claim_id}/start", json={"thread_id": "thread-1"})
    models(stub(decision("decline", 0)))
    run_id = new_dispatch(1)
    dispatcher.dispatch(run_id, 1)
    claim = get(claim_id)
    assert claim["thread_id"] == "thread-1"
    assert claim["decision"] == "decline"
    assert api.get_run(run_id)["totals"]["cost"] > 0


@pytest.mark.usefixtures("models")
def test_the_dispatcher_is_a_graph_with_no_model():
    graph = dispatcher.build()
    nodes = {name for name in graph.builder.nodes if not name.startswith("__")}
    assert nodes == {"list_claims", "work_claim"}
    assert graph.builder.nodes["__error_handler__work_claim"].is_error_handler
    policy = graph.builder.nodes["work_claim"].retry_policy
    assert isinstance(policy, RetryPolicy)
    assert policy.retry_on == harness.PROVIDER_LIMITS


def new_evaluation(eval_set: str, tiny: bool) -> dict:
    return runs_helpers.new_evaluation(eval_set, tiny, 2)


def queue_counts() -> dict[str, int]:
    statuses = [c["status"] for c in api.list_claims()]
    return {status: statuses.count(status) for status in set(statuses)}


def test_an_evaluation_leaves_the_queue_as_it_was(monkeypatch):
    before = queue_counts()
    run = new_evaluation("evaluation", True)

    def stand_in(claim_id: str, run_id: str) -> str:
        decline(claim_id)
        return f"{claim_id}: decline, $0.00."

    monkeypatch.setattr(harness, "work_in_run", stand_in)
    dispatcher.dispatch(run["run_id"], 2)
    copies = api.get_run(run["run_id"])["claims"]
    assert len(copies) == 5
    assert all(c["decision"] == "decline" for c in copies)
    assert queue_counts() == before
    assert all(c["status"] == "waiting" for c in api.list_claims())


def test_a_held_copy_ends_its_work_without_pausing(models):
    run = new_evaluation("evaluation", True)
    copy_id = run["claims"][0]["claim_id"]
    models(stub(*approval(copy_id, 1250)))
    line = harness.work_in_run(copy_id, run["run_id"])
    assert line.endswith("waiting for a handler's sign-off.")
    copy = get(copy_id)
    assert copy["status"] == "awaiting_signoff"
    assert copy["payment"] is None
    models(stub())
    worker = harness.claim_worker(run["run_id"])
    assert not harness.paused(worker, copy["thread_id"])
    assert worker.graph.get_state(harness.thread_config(copy["thread_id"])).next == ()


def test_a_dispatch_never_carries_on_a_copy(models):
    run = new_evaluation("evaluation", True)
    copy_id = run["claims"][0]["claim_id"]
    client.post(f"/api/claims/{copy_id}/start", json={"thread_id": "t1"})
    client.post("/api/runs/stop")
    assert copy_id not in claims.to_dispatch(api.list_claims())
    assert all(not c["claim_id"].endswith(run["run_id"][4:]) for c in api.list_claims())
    assert carry_on_in_progress() == []
    assert get(copy_id)["status"] == "in_progress"
