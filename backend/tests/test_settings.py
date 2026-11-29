import json

import pytest
from fastapi.testclient import TestClient

from backend.db import engine
from backend.main import app
from backend.seed import DATA
from backend.settings import price
from backend.tests.signin import MARCUS, as_agent, as_both, as_handler

client = TestClient(app, headers=as_both())
CLAIM = "/api/claims/CLM-1001"


def current() -> dict:
    return client.get("/api/settings").json()


def change(headers: dict[str, str], **values: object):
    return client.put("/api/settings", headers=headers, json={**current(), **values})


def test_the_settings_start_with_the_labs_values_and_the_companys_limit():
    settings = current()
    lab = json.loads((DATA / "settings.json").read_text())
    assert settings["approval_limit"] == 1000
    assert (
        settings["objectives"] == lab["objectives"] == {"accuracy": 0.6, "grade": 1.0}
    )
    assert settings["noise"]["cost_per_claim"] == 0.15
    assert settings["tolerance"]["cost_per_claim"] == 1.0
    assert settings["round_spending_limit"] == 0.5
    assert settings["round_concurrency"] == 25


def test_a_change_records_who_made_it_and_when():
    response = change(as_handler(), round_spending_limit=10.0)
    assert response.status_code == 200
    assert response.json()["round_spending_limit"] == 10.0
    changes = client.get("/api/settings/changes").json()
    assert [(c["setting"], c["value"], c["handler_name"]) for c in changes] == [
        ("round_spending_limit", "10.0", "Dana Whitfield")
    ]
    assert changes[0]["at"]


def test_only_a_senior_handler_changes_a_setting():
    key_only = TestClient(app, headers=as_agent())
    body = {**current(), "approval_limit": 500}
    assert key_only.put("/api/settings", json=body).status_code == 401
    response = change(as_handler(MARCUS), approval_limit=500)
    assert response.status_code == 403
    assert (
        "Marcus Oyelaran can't sign off payouts over the limit"
        in (response.json()["detail"])
    )
    assert current()["approval_limit"] == 1000
    assert client.get("/api/settings/changes").json() == []


def test_settings_out_of_range_are_refused():
    assert change(as_handler(), round_concurrency=26).status_code == 422
    assert change(as_handler(), approval_limit=0).status_code == 422


def start_and_decide(claim: str, payout: float):
    client.post(f"/api/claims/{claim}/start", json={"thread_id": "t1"})
    return client.post(
        f"/api/claims/{claim}/decision",
        json={
            "decision": "approve",
            "payout": payout,
            "reasons": "R.",
            "policy_section": "3",
        },
    ).json()


def test_a_new_limit_applies_to_the_decisions_recorded_after_it():
    held = start_and_decide("CLM-1001", 800)
    assert held["status"] == "in_progress"  # under $1,000: paid without a sign-off
    change(as_handler(), approval_limit=500)
    later = start_and_decide("CLM-1002", 800)
    assert later["status"] == "awaiting_signoff"
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"


def test_the_models_allowed_with_their_efforts_and_prices(monkeypatch):
    monkeypatch.delenv("MODEL_NAME", raising=False)
    models = {m["model"]: m for m in client.get("/api/models").json()}
    assert models["qwen/qwen3.8-27b"]["reasoning_efforts"] == ["default"]
    assert models["openai/gpt-oss-120b"]["input_price"] == 0.15
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert client.get("/api/models").json() == [
        {
            "model": "openrouter/free",
            "reasoning_efforts": ["default"],
            "input_price": 0,
            "output_price": 0,
        }
    ]


def test_the_checks_model_is_priced_but_not_a_model_allowed():
    with engine().connect() as db:
        assert price(db, "openai/gpt-6-luna", 1000, 100) == pytest.approx(0.00015)
    allowed = {m["model"] for m in client.get("/api/models").json()}
    assert "openai/gpt-6-luna" not in allowed
