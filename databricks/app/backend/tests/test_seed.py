import json

from fastapi.testclient import TestClient

from backend.db import engine, setting
from backend.main import app
from backend.paths import CONTEXT
from backend.tests.signin import as_both

client = TestClient(app, headers=as_both())


def test_the_plans_come_from_the_context_layer():
    with engine().connect() as db:
        plans = json.loads(setting(db, "plans"))
    assert set(plans) == {"plans", "add_ons", "deductible_applies_to"}
    assert [p["plan"] for p in plans["plans"]] == ["economy", "premium", "first"]
    assert (CONTEXT / "plans.yaml").is_file()


def test_a_policy_reads_its_plan_from_the_seeded_plans():
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"]["name"].startswith("UnderCover")
    assert policy["deductible_applies_to"] == ["baggage", "emergency_medical"]


def test_seeding_keeps_the_manuals_version():
    with engine().connect() as db:
        assert setting(db, "claims_manual_version") == "2026.2"
