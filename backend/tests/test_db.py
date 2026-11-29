from fastapi.testclient import TestClient
from sqlalchemy import NullPool

from backend import db, seed
from backend.main import app
from backend.tests.signin import as_both

client = TestClient(app, headers=as_both())


def test_sqlite_on_undercover_db_without_database_url(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "x.db"))
    assert db.database_url() == f"sqlite:///{tmp_path / 'x.db'}"
    assert db.engine().dialect.name == "sqlite"


def test_supabase_in_our_schema_with_at_most_four_connections(monkeypatch):
    built = {}
    monkeypatch.setattr(
        db, "create_engine", lambda url, **kwargs: built.update(url=url, **kwargs)
    )
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@host:5432/postgres")
    db.engine_for.cache_clear()
    db.engine()
    db.engine_for.cache_clear()
    assert built["url"] == "postgresql+psycopg://user:pw@host:5432/postgres"
    assert built["pool_size"] == 4
    assert built["max_overflow"] == 0
    assert built["connect_args"] == {"options": "-c search_path=undercover"}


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


def test_on_lambda_a_connection_for_each_request_with_no_prepared_statements(
    monkeypatch,
):
    built = {}
    monkeypatch.setattr(
        db, "create_engine", lambda url, **kwargs: built.update(url=url, **kwargs)
    )
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@host:6543/postgres")
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "undercover-app")
    db.engine_for.cache_clear()
    db.engine()
    db.engine_for.cache_clear()
    assert built["poolclass"] is NullPool
    assert built["connect_args"] == {"prepare_threshold": None}
    assert built["execution_options"] == {"schema_translate_map": {None: "undercover"}}
    assert "pool_size" not in built
