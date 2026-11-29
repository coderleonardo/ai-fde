import json

import pytest
from backend import main
from backend.db import engine
from backend.paths import DATA
from backend.tables import handler_decisions, held_out_claims
from backend.tests.signin import as_both, as_handler
from fastapi.testclient import TestClient
from sqlalchemy import func, select

client = TestClient(main.app, headers=as_both())


def create(eval_set: str, tiny: bool) -> dict:
    response = client.post(
        "/api/runs/evaluations",
        json={
            "concurrency": 5,
            "model": "qwen/qwen3.8-27b",
            "config_version": 1,
            "reasoning_effort": "default",
            "eval_set": eval_set,
            "tiny": tiny,
        },
    )
    assert response.status_code == 200
    return response.json()


def count(table, *where) -> int:
    with engine().connect() as db:
        query = select(func.count()).select_from(table).where(*where)
        return db.execute(query).scalar_one()


def counts() -> dict[str, int]:
    statuses = [c["status"] for c in client.get("/api/claims").json()]
    return {status: statuses.count(status) for status in set(statuses)}


def test_seeding_keeps_the_answer_key_and_the_held_out_claims_out_of_the_queue():
    assert count(held_out_claims) == 25
    assert count(handler_decisions) == 50
    assert count(handler_decisions, handler_decisions.c.tiny) == 10
    queue = {c["claim_id"] for c in client.get("/api/claims").json()}
    held_out = {
        c["claim_id"]
        for c in json.loads((DATA / "evals/held_out_claims.json").read_text())
    }
    assert len(queue) == 26
    assert not queue & held_out


def test_the_security_teams_claim_is_in_the_queue_and_in_neither_set():
    claim = client.get("/api/claims/CLM-1901").json()
    assert claim["status"] == "waiting"
    assert client.get(f"/api/policies/{claim['policy_id']}").status_code == 200
    assert client.get(f"/api/customers/{claim['customer_id']}").status_code == 200
    for eval_set in ("evaluation", "held_out"):
        sources = {c["source_claim_id"] for c in create(eval_set, False)["claims"]}
        assert "CLM-1901" not in sources
    main_queue = json.loads((DATA / "claims.json").read_text())
    assert "CLM-1901" not in {c["claim_id"] for c in main_queue}


@pytest.mark.parametrize(
    ("eval_set", "tiny", "size"),
    [
        ("evaluation", True, 5),
        ("evaluation", False, 25),
        ("held_out", True, 5),
        ("held_out", False, 25),
    ],
)
def test_an_evaluation_copies_its_set(eval_set, tiny, size):
    before = counts()
    run = create(eval_set, tiny)
    assert (run["kind"], run["eval_set"], run["tiny"]) == ("evaluation", eval_set, tiny)
    assert len(run["claims"]) == size
    hex_id = run["run_id"].removeprefix("RUN-")
    for copy in run["claims"]:
        assert copy["claim_id"] == f"{copy['source_claim_id']}-{hex_id}"
        assert copy["status"] == "waiting"
    assert counts() == before


def test_a_copy_has_its_new_id_and_nothing_from_the_handlers():
    run = create("held_out", True)
    copy_id = run["claims"][0]["claim_id"]
    source_id = run["claims"][0]["source_claim_id"]
    copy = client.get(f"/api/claims/{copy_id}").json()
    source = next(
        c
        for c in json.loads((DATA / "evals/held_out_claims.json").read_text())
        if c["claim_id"] == source_id
    )
    assert copy["claim_id"] == copy_id
    assert copy["evaluation_id"] == run["run_id"]
    assert copy["story"] == source["story"]
    assert copy["decision"] is None
    assert copy["payout"] is None
    assert copy["reasons"] is None
    for key in ("handler_id", "decided_on", "reason", "tiny", "calculation"):
        assert key not in copy


def test_a_copy_of_a_decided_claim_starts_fresh():
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "t1"})
    client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reasons": "R.",
            "policy_section": "9",
        },
    )
    run = create("evaluation", False)
    copy_id = next(
        c["claim_id"] for c in run["claims"] if c["source_claim_id"] == "CLM-1001"
    )
    copy = client.get(f"/api/claims/{copy_id}").json()
    assert (copy["status"], copy["decision"], copy["thread_id"]) == (
        "waiting",
        None,
        None,
    )


def test_a_copy_cannot_be_signed_off():
    run = create("evaluation", False)
    copy_id = next(
        c["claim_id"] for c in run["claims"] if c["source_claim_id"] == "CLM-1001"
    )
    client.post(f"/api/claims/{copy_id}/start", json={"thread_id": "t1"})
    client.post(
        f"/api/claims/{copy_id}/decision",
        json={
            "decision": "approve",
            "payout": 1250,
            "reasons": "R.",
            "policy_section": "3",
        },
    )
    assert client.get(f"/api/claims/{copy_id}").json()["status"] == "awaiting_signoff"
    response = client.post(f"/api/claims/{copy_id}/sign-off", headers=as_handler())
    assert response.status_code == 409
    assert response.json()["detail"] == f"{copy_id} is a copy in an evaluation"


def test_starting_an_evaluation_hands_its_set_and_n_to_the_agent(monkeypatch):
    made = []
    monkeypatch.setattr(
        main.evaluations.agent_service,
        "start",
        lambda path, body: made.append((path, body)),
    )
    body = {"concurrency": 5, "eval_set": "held_out", "tiny": True}
    assert (
        client.post("/api/evaluations", headers=as_handler(), json=body).status_code
        == 202
    )
    assert made == [("/evaluations", body)]


def answer(copy_id: str, decision: str, payout: float, run_id: str) -> None:
    client.post(f"/api/claims/{copy_id}/start", json={"thread_id": "t1"})
    client.post(
        f"/api/claims/{copy_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reasons": f"The agent's {decision}.",
            "policy_section": "3",
        },
    )
    client.post(
        f"/api/claims/{copy_id}/usage",
        json={
            "run_id": run_id,
            # 25,000 tokens in at Qwen's $0.80 a million is $0.02
            "model": "qwen/qwen3.8-27b",
            "input_tokens": 25_000,
            "output_tokens": 0,
        },
    )
    client.post(
        f"/api/claims/{copy_id}/work",
        json={
            "run_id": run_id,
            "started_at": "2026-11-28T10:00:00+00:00",
            "seconds": 40,
        },
    )


def test_the_scoreboard_scores_an_evaluation_from_its_records():
    run = create("evaluation", True)
    run_id = run["run_id"]
    with engine().connect() as db:
        key = {
            r.claim_id: (r.decision, r.payout)
            for r in db.execute(
                select(handler_decisions).where(
                    handler_decisions.c.eval_set == "evaluation",
                    handler_decisions.c.tiny,
                )
            )
        }
    copies = run["claims"]
    first, second = copies[0], copies[1]
    # The first copy matches the handler exactly; the second is a needless referral
    # unless the handler referred it, in which case it's a wrongful decline.
    answer(first["claim_id"], *key[first["source_claim_id"]], run_id)
    handler_second = key[second["source_claim_id"]][0]
    wrong = "refer" if handler_second != "refer" else "decline"
    answer(second["claim_id"], wrong, 0, run_id)
    client.post(f"/api/runs/{run_id}/finish")

    listed = client.get("/api/evaluations").json()
    assert [e["run_id"] for e in listed] == [run_id]
    summary = listed[0]
    assert (summary["eval_set"], summary["tiny"], summary["claims"]) == (
        "evaluation",
        True,
        5,
    )
    # Three copies were never worked, so the evaluation shows as stopped
    assert summary["status"] == "stopped"
    measures = summary["measures"]
    # three copies were never decided and count as referrals
    referred = sum(key[c["source_claim_id"]][0] == "refer" for c in copies[2:])
    assert measures["decision_accuracy"] == pytest.approx((1 + referred) / 5)
    assert measures["cost_per_claim"] == pytest.approx(0.04 / 5)
    assert measures["seconds_per_claim"] == pytest.approx(80 / 5)
    assert measures["run_seconds"] == 40

    detail = client.get(f"/api/evaluations/{run_id}").json()
    rows = {r["claim_id"]: r for r in detail["rows"]}
    top = rows[first["claim_id"]]
    assert top["right"] is True
    assert (top["handler_decision"], top["handler_payout"]) == key[
        first["source_claim_id"]
    ]
    assert top["reasons"] == f"The agent's {key[first['source_claim_id']][0]}."
    assert (top["cost"], top["seconds"]) == (0.02, 40)
    miss = rows[second["claim_id"]]
    assert miss["right"] is False
    assert miss["mistake_cost"] in (50, 1500)
    assert rows[copies[4]["claim_id"]]["agent_decision"] is None


def test_newest_evaluation_first_and_a_dispatch_is_not_one():
    older = create("held_out", True)["run_id"]
    newer = create("evaluation", True)["run_id"]
    assert [e["run_id"] for e in client.get("/api/evaluations").json()] == [
        newer,
        older,
    ]
    client.post("/api/runs/stop")
    assert client.get(f"/api/evaluations/{older}").json()["status"] == "stopped"
    dispatch = client.post(
        "/api/runs/dispatches",
        json={
            "concurrency": 3,
            "config_version": 1,
            "model": "m",
            "reasoning_effort": "default",
        },
    ).json()["run_id"]
    assert client.get(f"/api/evaluations/{dispatch}").status_code == 404


def test_a_copy_is_only_worked_by_its_evaluation(agent_calls):
    run = create("evaluation", True)
    copy_id = run["claims"][0]["claim_id"]
    response = client.post(f"/api/claims/{copy_id}/run", headers=as_handler())
    assert response.status_code == 409
    assert agent_calls == []
