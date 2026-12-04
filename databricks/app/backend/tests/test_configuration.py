from fastapi.testclient import TestClient
from sqlalchemy import insert

from backend.configuration import diff
from backend.db import engine
from backend.main import app
from backend.records import INSTRUCTIONS
from backend.tables import config_versions
from backend.tests.signin import as_both

client = TestClient(app, headers=as_both())


def add_version(version: int, instructions: str, model: str = "openai/gpt-oss-20b"):
    with engine().begin() as db:
        db.execute(
            insert(config_versions).values(
                version=version,
                instructions=instructions,
                model=model,
                reasoning_effort="low",
                reason="Fewer approvals of claims the handlers declined",
                proposed_by="improver",
                approved_by="HND-01",
                approved_at="2026-11-28T10:00:00+00:00",
                created_at="2026-11-28T10:00:00+00:00",
            )
        )


def test_version_1_is_the_claim_agent_as_it_was_built():
    current = client.get("/api/configuration/current").json()
    assert current == {
        "version": 1,
        "instructions": (INSTRUCTIONS / "claim.md").read_text(encoding="utf-8"),
        "model": "qwen/qwen3.8-27b",
        "reasoning_effort": "default",
    }
    versions = client.get("/api/configuration/versions").json()
    assert [(v["version"], v["current"], v["proposed_by"]) for v in versions] == [
        (1, True, "seed")
    ]


def test_recipe_1_is_the_labs_first_recipe():
    recipes = client.get("/api/recipes").json()
    assert len(recipes) == 1
    assert recipes[0]["recipe"].startswith("1. Call read_results")
    assert "propose_recipe" in recipes[0]["recipe"]
    assert recipes[0]["current"] is True


def test_the_claim_agents_view_of_a_version_holds_no_scores():
    add_version(2, "New instructions.")
    view = client.get("/api/configuration/versions/2").json()
    assert set(view) == {"version", "instructions", "model", "reasoning_effort"}
    assert client.get("/api/configuration/versions/9").status_code == 404


def test_a_versions_diff_shows_what_it_changed_from_the_one_before():
    first = client.get("/api/configuration/current").json()["instructions"]
    add_version(2, first.replace("Never accuse", "Never, ever, accuse"))
    changed = client.get("/api/configuration/versions/2/diff").json()
    assert changed["before"]["model"] == "qwen/qwen3.8-27b"
    assert changed["after"]["model"] == "openai/gpt-oss-20b"
    kinds = {line["kind"] for line in changed["lines"]}
    assert {"added", "removed", "gap"} <= kinds
    removed = [line["text"] for line in changed["lines"] if line["kind"] == "removed"]
    assert any("Never accuse" in text for text in removed)
    first_diff = client.get("/api/configuration/versions/1/diff").json()
    assert first_diff["before"] is None
    assert all(line["kind"] in ("added", "gap") for line in first_diff["lines"])


def test_diff_marks_each_line():
    lines = diff("a\nb\nc", "a\nB\nc")
    assert [(line.kind, line.text) for line in lines] == [
        ("gap", "@@ -1,3 +1,3 @@"),
        ("same", "a"),
        ("removed", "b"),
        ("added", "B"),
        ("same", "c"),
    ]
