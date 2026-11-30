import time

import pytest
from agent import api, harness
from agent.tests.stubs import CHECK_MODEL, MODEL, approval, decision, stub
from backend.db import engine
from backend.main import app
from backend.settings import price
from backend.tables import usage, work_times
from backend.tests.signin import as_both, as_handler
from backend.usage import claim_totals, run_totals
from fastapi.testclient import TestClient
from sqlalchemy import select

client = TestClient(app, headers=as_both())
CLAIM = "CLM-1001"


def rows(table) -> list[dict]:
    with engine().connect() as db:
        return [r._asdict() for r in db.execute(select(table)).all()]


def test_a_call_is_priced_from_its_tokens_and_the_models_allowed(monkeypatch):
    monkeypatch.delenv("MODEL_NAME", raising=False)
    with engine().connect() as db:
        assert price(db, MODEL, 1_000_000, 0) == pytest.approx(0.80)
        assert price(db, MODEL, 0, 1_000_000) == pytest.approx(4.00)
        assert price(db, MODEL, 2500, 300) == pytest.approx(0.0032)
        assert price(db, "openai/gpt-oss-20b", 1_000_000, 0) == pytest.approx(0.075)
        assert price(db, "some/other-model", 2500, 300) == 0
        monkeypatch.setenv("MODEL_NAME", "openrouter/free")
        assert price(db, "openrouter/free", 2500, 300) == 0


def new_run() -> str:
    settings = harness.run_settings(api.get_current_configuration())
    return api.create_dispatch(3, settings)["run_id"]


def test_each_model_call_is_recorded_with_its_claim_and_run(models):
    client.post(f"/api/claims/{CLAIM}/start", json={"thread_id": "t1"})
    models(stub(("get_claim", {}), decision("decline", 0)))
    harness.work_claim(CLAIM, "t1", run_id := new_run())
    calls = rows(usage)
    assert [(c["claim_id"], c["run_id"], c["model"]) for c in calls] == [
        (CLAIM, run_id, CHECK_MODEL),
        (CLAIM, run_id, MODEL),
        (CLAIM, run_id, MODEL),
    ]
    assert calls[1]["input_tokens"] == 1000
    assert calls[1]["output_tokens"] == 100
    assert calls[1]["cost"] == pytest.approx(0.0012)
    # The check's call at Luna's $0.10 in and $0.50 out a million
    assert calls[0]["cost"] == pytest.approx(0.00015)
    with engine().connect() as db:
        totals = run_totals(db, run_id)
    assert totals.cost == pytest.approx(0.00255)
    assert totals.input_tokens == 3000


def test_work_time_leaves_out_the_wait_for_a_sign_off(models):
    models(stub(*approval(CLAIM, 1250)))
    harness.run_claim(CLAIM, "t1")
    time.sleep(1.5)
    client.post(f"/api/claims/{CLAIM}/sign-off", headers=as_handler())
    models(stub())
    assert harness.resume_claim(CLAIM) == "CLM-1001: approve, $1,250.00, paid."
    spells = rows(work_times)
    assert len(spells) == 2
    assert all(s["run_id"] is None for s in spells)
    with engine().connect() as db:
        totals = claim_totals(db, CLAIM)
    assert totals.agent_seconds < 1.5
    assert totals.wall_seconds >= 1


def test_a_failed_claim_records_its_time_and_calls(models):
    client.post(f"/api/claims/{CLAIM}/start", json={"thread_id": "t1"})
    models(stub(("get_claim", {})))
    run_id = new_run()
    line = harness.work_claim(CLAIM, "t1", run_id)
    assert line == "CLM-1001: failed and back in the queue to try again."
    assert len(rows(usage)) == 3
    assert [s["run_id"] for s in rows(work_times)] == [run_id]


def test_recording_on_a_missing_claim_is_refused():
    body = {"run_id": None, "started_at": "2026-11-28T10:00:00+00:00", "seconds": 1}
    assert client.post("/api/claims/CLM-9999/work", json=body).status_code == 404
