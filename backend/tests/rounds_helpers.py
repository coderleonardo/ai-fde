"""Playing out a round through the API, as the agent's service records one."""

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.db import engine
from backend.main import app
from backend.tables import handler_decisions
from backend.tests.signin import as_both, as_handler

client = TestClient(app, headers=as_both())
VERSION_1 = {
    "config_version": 1,
    "model": "qwen/qwen3.8-27b",
    "reasoning_effort": "default",
}


def new_round(spending_limit: float = 100.0) -> dict:
    """Start a round as the service does, with room to spend unless a test says."""
    settings = client.get("/api/settings").json()
    client.put(
        "/api/settings",
        headers=as_handler(),
        json={**settings, "round_spending_limit": spending_limit},
    )
    response = client.post(
        "/api/rounds", json={"thread_id": str(uuid4()), "started_by": "HND-01"}
    )
    assert response.status_code == 200, response.text
    return response.json()


def labels(eval_set: str) -> dict[str, tuple[str, float]]:
    with engine().connect() as db:
        rows = db.execute(
            select(handler_decisions).where(handler_decisions.c.eval_set == eval_set)
        )
        return {r.claim_id: (r.decision, r.payout) for r in rows}


def wrong(decision: str) -> tuple[str, float]:
    """An answer that misses the handler's decision."""
    return ("decline", 0.0) if decision == "refer" else ("refer", 0.0)


def play(
    round_id: str,
    eval_set: str,
    version: dict = VERSION_1,
    right: int = 25,
    tokens: int = 10_000,
) -> dict:
    """Run one evaluation in a round: the first `right` copies answered as the
    handlers did and the rest missed, each costing its tokens and time."""
    created = client.post(
        f"/api/rounds/{round_id}/evaluations", json={"eval_set": eval_set, **version}
    )
    assert created.status_code == 200, created.text
    run = created.json()
    key = labels(eval_set)
    for i, copy in enumerate(run["claims"]):
        expected = key[copy["source_claim_id"]]
        decision, payout = expected if i < right else wrong(expected[0])
        claim = f"/api/claims/{copy['claim_id']}"
        client.post(f"/api/runs/{run['run_id']}/claims/{copy['claim_id']}")
        client.post(f"{claim}/start", json={"thread_id": "t1"})
        decided = client.post(
            f"{claim}/decision",
            json={
                "decision": decision,
                "payout": payout,
                "reasons": "The reasons.",
                "policy_section": "3",
            },
        ).json()
        if decided["status"] == "in_progress":  # an approval within the limit
            client.post(f"{claim}/pay", json={"amount": payout})
        client.post(
            f"{claim}/usage",
            json={
                "run_id": run["run_id"],
                "model": version["model"],
                "input_tokens": tokens,
                "output_tokens": 0,
            },
        )
        client.post(
            f"{claim}/work",
            json={
                "run_id": run["run_id"],
                "started_at": "2026-11-28T10:00:00+00:00",
                "seconds": 20.0,
            },
        )
    return client.post(f"/api/runs/{run['run_id']}/finish").json()


def first_evaluations(round_id: str, right: int = 20) -> None:
    """Version 1's three first evaluations: one on each set, then the held-out again."""
    for eval_set in client.get(f"/api/rounds/{round_id}/first-evaluations").json():
        play(round_id, eval_set, right=right)


def try_version(round_id: str, version: dict) -> int:
    """Propose a change, approve it as a handler and save it, as the round does."""
    change = {
        "instructions": "Better instructions.",
        "model": version["model"],
        "reasoning_effort": version["reasoning_effort"],
        "reason": "Fewer needless referrals",
    }
    after = client.post(f"/api/rounds/{round_id}/changes", json=change).json()
    proposal = after["proposals"][-1]["proposal_id"]
    client.post(
        f"/api/rounds/{round_id}/proposals/{proposal}/decision",
        json={"decision": "approve", "handler_id": "HND-01", "reason": ""},
    )
    saved = client.post(f"/api/rounds/{round_id}/adopt/change").json()
    return saved["version_tried"]
