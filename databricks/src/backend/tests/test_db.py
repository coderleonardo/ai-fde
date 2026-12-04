from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from backend import db, seed
from backend.main import app
from backend.tests.signin import as_both
from on_databricks import lakebase

ENDPOINT = "projects/undercover/branches/production/endpoints/primary"

client = TestClient(app, headers=as_both())


def test_sqlite_on_undercover_db_without_lakebase(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "x.db"))
    assert db.sqlite_url() == f"sqlite:///{tmp_path / 'x.db'}"
    assert db.engine().dialect.name == "sqlite"


def test_lakebase_in_our_schema_with_at_most_four_connections(monkeypatch):
    built = {}

    def make(url, **kwargs):
        built.update(url=url, **kwargs)
        return create_engine("sqlite://")

    monkeypatch.setattr(db, "create_engine", make)
    monkeypatch.setattr(lakebase, "sqlalchemy_url", lambda e: f"postgresql://{e}")
    monkeypatch.setattr(lakebase, "password", lambda e: f"token-for-{e}")
    monkeypatch.setenv("LAKEBASE_ENDPOINT", ENDPOINT)
    monkeypatch.delenv("LAKEBASE_SCHEMA", raising=False)
    db.lakebase_engine.cache_clear()
    engine = db.engine()
    db.lakebase_engine.cache_clear()
    assert built["url"] == f"postgresql://{ENDPOINT}"
    assert built["pool_size"] == 4
    assert built["max_overflow"] == 0
    assert built["connect_args"] == {"options": "-c search_path=undercover"}
    cparams: dict = {}
    for listener in engine.dialect.dispatch.do_connect:
        listener(engine.dialect, None, [], cparams)
    assert cparams == {"password": f"token-for-{ENDPOINT}"}


def test_reseeding_starts_again_from_data():
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "t1"})
    seed.reseed(db.engine())
    claims = client.get("/api/claims").json()
    assert len(claims) == 26
    assert {c["status"] for c in claims} == {"waiting"}


def test_creating_leaves_an_existing_database_alone():
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "t1"})
    seed.create(db.engine())
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"
