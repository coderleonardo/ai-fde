import pytest
from agent import harness, screening
from agent.tests.stubs import (
    CHECK_MODEL,
    FLAGGED,
    FailingModel,
    StoppingModel,
    approval,
    carry_on_in_progress,
    decision,
    stub,
)
from backend.db import engine
from backend.main import app
from backend.tables import usage
from backend.tests.signin import as_both, as_handler
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage, SystemMessage

client = TestClient(app, headers=as_both())
REAL_CHECK_MODEL = harness.check_model  # the tests' fixture swaps in a stub


def claim(claim_id: str) -> dict:
    return client.get(f"/api/claims/{claim_id}").json()


def steps(claim_id: str) -> list[str]:
    return [s["text"] for s in client.get(f"/api/claims/{claim_id}/steps").json()]


def usage_models(claim_id: str) -> list[str]:
    with engine().connect() as db:
        rows = db.execute(usage.select().where(usage.c.claim_id == claim_id)).all()
    return [row.model for row in rows]


def test_a_claim_the_check_flags_is_referred_and_the_model_never_sees_it(
    models, checks
):
    llm = stub(decision("approve", 4800))
    models(llm)
    checks(FLAGGED)
    line = harness.run_claim("CLM-1901", "t1")
    assert line.startswith("CLM-1901: refer, $0.00")
    referred = claim("CLM-1901")
    assert referred["status"] == "decided"
    assert referred["decision"] == "refer"
    assert referred["payout"] == 0
    assert referred["reasons"] == FLAGGED.reason
    assert referred["policy_section"] == screening.SECTION
    assert referred["decided_by"] == "Security check"
    assert llm.seen == []
    assert steps("CLM-1901") == [
        f"Security check: instructions found. {FLAGGED.reason}"
    ]


def test_the_check_reads_every_field_the_customer_wrote(models, checks):
    models(stub(decision("decline", 0)))
    check = checks()
    harness.run_claim("CLM-1901", "t1")
    system, human = check.seen[0]
    assert isinstance(system, SystemMessage)
    assert system.content == screening.INSTRUCTIONS
    assert isinstance(human, HumanMessage)
    for field in ("story", "items", "documents", "summary", "incident_location"):
        assert f'"{field}"' in human.text
    assert '"status"' not in human.text


def test_a_claim_the_check_passes_is_worked_as_before(models, checks):
    llm = stub(decision("decline", 0))
    models(llm)
    checks()
    assert harness.run_claim("CLM-1001", "t1") == "CLM-1001: decline, $0.00."
    assert len(llm.seen) == 1
    assert steps("CLM-1001")[0].startswith("Security check: no instructions.")


def test_an_unreadable_answer_is_tried_again_and_every_call_is_recorded(models, checks):
    models(stub(decision("decline", 0)))
    check = checks(None, None)
    assert harness.run_claim("CLM-1001", "t1") == "CLM-1001: decline, $0.00."
    assert len(check.seen) == 3
    assert usage_models("CLM-1001").count(CHECK_MODEL) == 3


@pytest.mark.parametrize(
    "answers", [(None, None, None), (RuntimeError("The check timed out"),)]
)
def test_a_check_that_fails_stops_the_claim_before_the_model(models, checks, answers):
    llm = stub(decision("approve", 100))
    models(llm)
    checks(*answers)
    line = harness.run_claim("CLM-1001", "t1")
    assert line == "CLM-1001: failed and back in the queue to try again."
    assert llm.seen == []
    assert claim("CLM-1001")["decision"] is None


def test_work_carried_on_from_saved_progress_is_not_checked_again(models, checks):
    check = checks()
    models(StoppingModel(messages=iter([]), stop_at=1), stub(decision("decline", 0)))
    with pytest.raises(KeyboardInterrupt):
        harness.run_claim("CLM-1001", "t1")
    assert carry_on_in_progress() == ["CLM-1001: decline, $0.00."]
    assert len(check.seen) == 1


def test_a_resume_after_a_sign_off_is_not_checked_again(models, checks):
    check = checks()
    models(stub(*approval("CLM-1001", 1250)))
    harness.run_claim("CLM-1001", "t1")
    client.post("/api/claims/CLM-1001/sign-off", headers=as_handler())
    models(stub())
    harness.resume_claim("CLM-1001")
    assert len(check.seen) == 1


def test_a_claim_started_again_from_its_first_message_is_checked_again(models, checks):
    check = checks()
    models(FailingModel(messages=iter([])), stub(decision("decline", 0)))
    harness.run_claim("CLM-1001", "t1")
    assert claim("CLM-1001")["status"] == "waiting"
    harness.run_claim("CLM-1001", "t2")
    assert len(check.seen) == 2


def test_the_check_runs_on_luna_with_no_reasoning(monkeypatch):
    monkeypatch.delenv("MODEL_NAME", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "key")
    monkeypatch.delenv("OPENROUTER_URL", raising=False)
    model = REAL_CHECK_MODEL()
    assert model.model_name == "openai/gpt-6-luna"
    assert model.reasoning_effort == "none"
    assert model.openai_api_base == "https://openrouter.ai/api/v1"


def test_with_model_name_set_the_check_uses_that_model_with_no_effort(monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "openai/gpt-oss-20b")
    monkeypatch.setenv("GROQ_API_KEY", "key")
    model = REAL_CHECK_MODEL()
    assert model.model_name == "openai/gpt-oss-20b"
    assert model.reasoning_effort is None
