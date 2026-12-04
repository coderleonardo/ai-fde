import logging
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from backend import copilot_service, handover, main
from backend.agent_runtime import AgentNotTaken
from backend.db import engine
from backend.tables import copilot_turns
from backend.tests import decisions
from backend.tests.signin import DANA, MARCUS, as_agent, as_handler

dana = TestClient(main.app, headers=as_handler(DANA))
marcus = TestClient(main.app, headers=as_handler(MARCUS))
agent = TestClient(main.app, headers=as_agent())
CARD = {"claim_id": "CLM-1003", "customer": "Ana Ruiz", "amount": 3750, "reason": "R"}


def start(message: str = "What needs me today?") -> dict:
    response = dana.post("/api/conversations", json={"message": message})
    assert response.status_code == 202, response.text
    return response.json()


def ids(conversation: dict) -> tuple[str, str]:
    return conversation["conversation_id"], conversation["turns"][-1]["turn_id"]


def turn_path(conversation: dict) -> str:
    conversation_id, turn_id = ids(conversation)
    return f"/api/conversations/{conversation_id}/turns/{turn_id}"


def send(conversation: dict, message: str = "And then?", client: TestClient = dana):
    return client.post(
        f"/api/conversations/{conversation['conversation_id']}/messages",
        json={"message": message},
    )


def finish(conversation: dict) -> None:
    response = dana.post(f"{turn_path(conversation)}/finish", json={"answer": "Done."})
    assert response.status_code == 200, response.text


def age(turn_id: str, minutes: int, column: str = "started_at") -> None:
    then = (datetime.now(UTC) - timedelta(minutes=minutes)).isoformat()
    with engine().begin() as db:
        db.execute(
            update(copilot_turns)
            .where(copilot_turns.c.turn_id == turn_id)
            .values({column: then})
        )


def test_a_message_starts_a_conversation_and_hands_the_turn_on(copilot_calls):
    conversation = start("Work the queue with 10 agents and tell me what needs me.")
    conversation_id, turn_id = ids(conversation)
    assert len(conversation_id) >= 33
    assert conversation["title"].startswith("Work the queue with 10 agents")
    assert conversation["turns"][0]["status"] == "working"
    [(payload, session)] = copilot_calls
    assert session == conversation_id
    sign_in = payload.pop("sign_in")
    assert handover.email_of(sign_in) == DANA
    assert payload == {
        "operation": "turn",
        "conversation_id": conversation_id,
        "turn_id": turn_id,
    }


def test_a_conversation_is_its_handlers_alone():
    conversation = start()
    conversation_id = conversation["conversation_id"]
    path = f"/api/conversations/{conversation_id}"
    assert marcus.get(path).status_code == 404
    assert send(conversation, client=marcus).status_code == 404
    assert (
        marcus.post(
            f"{turn_path(conversation)}/finish", json={"answer": "x"}
        ).status_code
        == 404
    )
    assert marcus.get("/api/conversations").json() == []
    assert [c["conversation_id"] for c in dana.get("/api/conversations").json()] == [
        conversation_id
    ]
    assert agent.get(path).status_code == 401, "the agent's key is no handler"


def test_one_turn_at_a_time():
    conversation = start()
    refused = send(conversation)
    assert refused.status_code == 409
    assert (
        refused.json()["detail"] == "The Copilot is still working on your last message"
    )
    finish(conversation)
    after = send(conversation, "Thanks.").json()
    assert [t["status"] for t in after["turns"]] == ["done", "working"]


def test_a_turn_working_for_20_minutes_shows_as_stopped_and_a_message_goes_ahead():
    conversation = start()
    _, turn_id = ids(conversation)
    age(turn_id, 21)
    shown = dana.get(f"/api/conversations/{conversation['conversation_id']}").json()
    assert shown["turns"][0]["status"] == "stopped"
    assert send(conversation).status_code == 202


def test_a_waiting_confirmation_holds_the_conversation_and_is_never_stopped():
    conversation = start()
    _, turn_id = ids(conversation)
    assert dana.post(f"{turn_path(conversation)}/pause", json=CARD).status_code == 200
    age(turn_id, 60)
    shown = dana.get(f"/api/conversations/{conversation['conversation_id']}").json()
    assert shown["turns"][0]["status"] == "waiting"
    assert shown["turns"][0]["confirmation"]["amount"] == 3750
    refused = send(conversation)
    assert (refused.status_code, refused.json()["detail"]) == (
        409,
        "Answer the confirmation first",
    )


def test_a_confirmation_is_answered_once_while_it_waits(copilot_calls):
    conversation = start()
    path = f"{turn_path(conversation)}/confirmation"
    assert dana.post(path, json={"answer": "sign_off"}).status_code == 409
    dana.post(f"{turn_path(conversation)}/pause", json=CARD)
    answered = dana.post(path, json={"answer": "sign_off"})
    assert answered.status_code == 202
    assert answered.json()["turns"][0]["status"] == "working"
    assert answered.json()["turns"][0]["answered_at"]
    assert copilot_calls[-1][0]["operation"] == "answer"
    assert copilot_calls[-1][0]["answer"] == "sign_off"
    assert dana.post(path, json={"answer": "cancel"}).status_code == 409


def test_a_turn_answered_after_its_confirmation_stops_20_minutes_after_the_answer():
    conversation = start()
    _, turn_id = ids(conversation)
    dana.post(f"{turn_path(conversation)}/pause", json=CARD)
    age(turn_id, 60)
    dana.post(f"{turn_path(conversation)}/confirmation", json={"answer": "cancel"})
    shown = dana.get(f"/api/conversations/{conversation['conversation_id']}").json()
    assert shown["turns"][0]["status"] == "working"
    age(turn_id, 21, "answered_at")
    shown = dana.get(f"/api/conversations/{conversation['conversation_id']}").json()
    assert shown["turns"][0]["status"] == "stopped"


def test_a_failed_turn_says_why_and_a_message_after_it_goes_ahead():
    conversation = start()
    failed = dana.post(f"{turn_path(conversation)}/fail", json={"error": "It broke"})
    assert (failed.json()["status"], failed.json()["error"]) == ("failed", "It broke")
    assert send(conversation).status_code == 202


def test_a_turn_the_copilot_didnt_take_fails_with_the_reason(monkeypatch):
    def not_taken(payload: dict, conversation_id: str) -> None:
        raise AgentNotTaken("Connection refused")

    monkeypatch.setattr(copilot_service, "start", not_taken)
    response = dana.post("/api/conversations", json={"message": "Hello"})
    assert response.status_code == 503
    assert response.json()["detail"] == "The Copilot isn't answering"
    [summary] = dana.get("/api/conversations").json()
    shown = dana.get(f"/api/conversations/{summary['conversation_id']}").json()
    assert shown["turns"][0]["status"] == "failed"
    assert (
        shown["turns"][0]["error"] == "The Copilot didn't take it: Connection refused"
    )


def test_steps_and_usage_are_recorded_with_the_turn():
    conversation = start()
    conversation_id, _ = ids(conversation)
    step = dana.post(
        f"{turn_path(conversation)}/steps",
        json={
            "kind": "claims",
            "tool": "get_claim",
            "input": "CLM-1012",
            "detail": "x",
        },
    ).json()
    assert step["state"] == "working"
    ended = dana.post(
        f"/api/conversations/{conversation_id}/steps/{step['step_id']}/end",
        json={"state": "done", "detail": "y" * 5000, "reason": None},
    ).json()
    assert (ended["state"], len(ended["detail"])) == ("done", 2000)
    assert ended["ended_at"]
    usage = {
        "model": "openai/gpt-6-luna",
        "input_tokens": 1_000_000,
        "output_tokens": 0,
    }
    turn = dana.post(f"{turn_path(conversation)}/usage", json=usage).json()
    assert (turn["model_calls"], turn["cost"]) == (1, pytest.approx(0.10))


def test_the_hand_over_is_never_kept(caplog, tmp_path, copilot_calls):
    caplog.set_level(logging.DEBUG)
    conversation = start()
    sign_in = copilot_calls[0][0]["sign_in"]
    dana.post(f"{turn_path(conversation)}/fail", json={"error": "It broke"})
    stored = (tmp_path / "undercover.db").read_bytes()
    assert sign_in.encode() not in stored
    assert sign_in not in caplog.text


def test_a_payout_over_the_limit_is_counted_with_its_sign_off():
    counted = dana.get("/api/payouts/over-limit").json()
    assert counted == {"approval_limit": 1000, "paid_over_limit": 0, "signed_off": 0}
    agent.post("/api/claims/CLM-1003/start", json={"thread_id": "t1"})
    decisions.decide(agent, "CLM-1003", "approve", 1250)
    dana.post("/api/claims/CLM-1003/sign-off")
    counted = dana.get("/api/payouts/over-limit").json()
    assert (counted["paid_over_limit"], counted["signed_off"]) == (1, 1)


def test_customers_are_found_by_every_word_of_their_name():
    [found] = dana.get("/api/customers/search", params={"name": "stuart PRICE"}).json()
    assert found["customer"]["name"] == "Stuart Price"
    assert found["policy_ids"] == ["POL-2010"]
    assert dana.get("/api/customers/search", params={"name": "nobody"}).json() == []
    assert dana.get("/api/customers/search").status_code == 422


def test_a_handler_reads_a_run_and_the_queue_names_each_claims_customer():
    run = dana.post("/api/dispatches", json={"concurrency": 1}).json()
    assert dana.get(f"/api/runs/{run['run_id']}").json()["status"] == "running"
    first = dana.get("/api/claims").json()[0]
    assert first["customer_id"].startswith("CUS-")
