import json
from itertools import count
from uuid import uuid4

import pytest
from agent import api, graph, harness
from agent.tests.stubs import FailingModel, StubModel, approval, decision, reply, stub
from backend.db import engine
from backend.main import app
from backend.records import INSTRUCTIONS
from backend.tables import config_versions
from backend.tests import runs_helpers
from backend.tests.signin import as_both
from backend.versions import CURRENT_CONFIG, make_current
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import ToolMessage
from sqlalchemy import insert

from context import files

client = TestClient(app, headers=as_both())
CLAIM = "CLM-1001"


@pytest.fixture
def run(models):
    """Run the agent on a claim with a stub model."""

    def run(llm: BaseChatModel, claim_id: str = CLAIM) -> str:
        models(llm)
        return harness.run_claim(claim_id, str(uuid4()))

    return run


def read(document: str, number: int) -> tuple[str, dict]:
    return ("read_section", {"document": document, "number": number})


def get(claim_id: str = CLAIM) -> dict:
    return client.get(f"/api/claims/{claim_id}").json()


def steps(claim_id: str = CLAIM) -> list[str]:
    return [s["text"] for s in client.get(f"/api/claims/{claim_id}/steps").json()]


def failing() -> FailingModel:
    return FailingModel(messages=iter([]))


def test_a_full_run_looks_things_up_and_records_the_decision(run):
    llm = stub(
        ("get_claim", {}),
        ("get_policy", {}),
        ("get_customer", {}),
        ("search_documents", {"query": "repeat claims"}),
        read("wording", 3),
        read("manual", 9),
        ("get_plan", {"plan": "premium"}),
        decision("decline", 0),
        final="Declined, $0.00.",
    )
    assert run(llm) == "CLM-1001: decline, $0.00."
    claim = get()
    assert claim["status"] == "decided"
    assert claim["reasons"] == "The reasons."
    assert claim["decided_by"] == "UnderCover Agent, configuration version 1"
    assert claim["manual_version"] == "2026.2"
    section = llm.seen[5][-1]
    assert isinstance(section, ToolMessage)
    assert json.loads(section.text)["title"] == "3. Trip Delay"
    search = json.loads(llm.seen[4][-1].text)
    assert ("manual", 9) in {(s["document"], s["number"]) for s in search["sections"]}


def test_the_worker_reads_its_own_claim(run):
    run(stub(("get_claim", {})))
    assert steps()[2].startswith('get_claim returned: {\n  "claim_id": "CLM-1001"')


def test_steps_are_recorded_in_order(run):
    run(stub(read("manual", 99)))
    assert steps()[:4] == [
        "Security check: no instructions. The customer only describes the loss.",
        'Called read_section({"document": "manual", "number": 99})',
        "No section 99 in the manual. It has: "
        + "; ".join(s["title"] for s in files.SECTIONS if s["document"] == "manual"),
        "Finished: Done.",
    ]


def test_an_approval_within_the_limit_is_paid_by_the_graph(run):
    llm = stub(*approval(CLAIM, 420))
    assert run(llm) == "CLM-1001: approve, $420.00, paid."
    claim = get()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420
    assert claim["calculation"]["payout"] == 420
    assert steps()[-1] == "Paid $420.00"
    assert len(llm.seen) == 2, "once the decision is recorded, the model isn't called"


def test_the_worker_works_out_the_payout_with_the_payout_tool(run):
    lines = [{"description": "Hotel", "amount": 5000, "kind": "hotel", "nights": 2}]
    llm = stub(
        ("calculate_payout", {"benefit": "trip_delay", "lines": lines}),
        decision("approve", 1500),
    )
    run(llm, "CLM-1015")
    result = llm.seen[1][-1]
    assert isinstance(result, ToolMessage)
    assert '"payout": 1500.0' in result.text
    assert get("CLM-1015")["payout"] == 1500


def test_the_system_prompt_is_the_claim_instructions(run):
    llm = stub()
    run(llm)
    claim_text = (INSTRUCTIONS / "claim.md").read_text(encoding="utf-8")
    assert llm.seen[0][0].text == claim_text
    current = client.get("/api/configuration/current").json()
    assert current["instructions"] == claim_text


def test_each_claim_gets_a_fresh_worker(run):
    second = stub(("get_claim", {}))
    run(stub(("get_claim", {})), "CLM-1001")
    run(second, "CLM-1002")
    opening = second.seen[0]
    assert len(opening) == 2
    assert opening[1].text == "Work claim CLM-1002."
    assert all("CLM-1001" not in m.text for m in opening)


def test_a_failed_worker_returns_the_claim_to_the_queue(run):
    assert run(failing()) == "CLM-1001: failed and back in the queue to try again."
    claim = get()
    assert claim["status"] == "waiting"
    assert claim["failures"] == 1
    assert steps()[-1] == "Failed (try 1 of 2): RuntimeError: Rate limited"


def test_a_second_failure_leaves_the_claim_for_a_handler(run):
    run(failing())
    assert run(failing()).startswith("CLM-1001: left for a handler.")
    assert get()["decision"] == "refer"


def test_a_worker_that_never_decides_is_a_failure(run):
    run(stub(("get_claim", {})))
    assert get()["failures"] == 1
    assert "without recording a decision" in steps()[-1]


def test_the_worker_stops_at_the_call_limit(run):
    looping = StubModel(
        messages=(
            reply(tool_calls=[{"name": "get_claim", "args": {}, "id": str(i)}])
            for i in count()
        )
    )
    line = run(looping)
    assert len(looping.seen) == graph.CALL_LIMIT == 30
    assert line == "CLM-1001: failed and back in the queue to try again."
    assert get()["failures"] == 1
    assert "CallLimitReached: Stopped at 30 model calls" in steps()[-1]


def test_the_model_is_the_versions_on_groq(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    qwen = {"version": 1, "model": "qwen/qwen3.8-27b", "reasoning_effort": "default"}
    llm = harness.model(qwen)
    assert llm.model_name == "qwen/qwen3.8-27b"
    assert llm.openai_api_base == "https://api.groq.com/openai/v1"
    assert llm.reasoning_effort is None
    oss = {**qwen, "model": "openai/gpt-oss-120b", "reasoning_effort": "medium"}
    assert harness.model(oss).reasoning_effort == "medium"
    assert harness.run_settings(oss) == {
        "config_version": 1,
        "model": "openai/gpt-oss-120b",
        "reasoning_effort": "medium",
    }


def test_model_name_runs_every_version_on_that_model(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("MODEL_NAME", "openai/gpt-oss-20b")
    oss = {"version": 2, "model": "openai/gpt-oss-120b", "reasoning_effort": "high"}
    llm = harness.model(oss)
    assert (llm.model_name, llm.reasoning_effort) == ("openai/gpt-oss-20b", None)
    assert harness.run_settings(oss)["reasoning_effort"] == "default"


def test_a_claim_agent_works_from_its_runs_version(models):
    with engine().begin() as db:
        db.execute(
            insert(config_versions).values(
                version=2,
                instructions="Version 2's instructions.",
                model="openai/gpt-oss-20b",
                reasoning_effort="low",
                reason="A test",
                proposed_by="improver",
                created_at="2026-11-28T10:00:00+00:00",
            )
        )
        make_current(db, CURRENT_CONFIG, 2)
    run_id = runs_helpers.new_dispatch()["run_id"]  # on version 2
    with engine().begin() as db:
        make_current(db, CURRENT_CONFIG, 1)
    llm = stub(decision("decline", 0))
    models(llm)
    harness.work_in_run(CLAIM, run_id)
    assert llm.seen[0][0].text == "Version 2's instructions."
    assert api.get_run(run_id)["config_version"] == 2

    alone = stub(decision("decline", 0))
    models(alone)
    harness.run_claim("CLM-1002", "t2")
    assert alone.seen[0][0].text.startswith("# Working a claim")
