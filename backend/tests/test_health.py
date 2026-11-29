from fastapi.testclient import TestClient
from sqlalchemy import inspect

from backend.db import engine
from backend.main import app
from backend.tests.signin import as_both

client = TestClient(app, headers=as_both())


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_the_database_is_seeded_at_startup(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "new.db"))
    assert not inspect(engine()).has_table("claims")
    with TestClient(app):
        assert len(client.get("/api/claims").json()) == 25
