from types import SimpleNamespace

import pytest

from on_databricks import lakebase, workspace

ENDPOINT = "projects/undercover/branches/dev/endpoints/primary"
HOST = "ep-test.database.us-east-2.cloud.databricks.com"


class StubPostgres:
    def __init__(self, expires: float) -> None:
        self.expires = expires
        self.issued = 0

    def get_endpoint(self, name: str):
        return SimpleNamespace(status=SimpleNamespace(hosts=SimpleNamespace(host=HOST)))

    def generate_database_credential(self, endpoint: str):
        self.issued += 1
        return SimpleNamespace(
            token=f"token-{self.issued}",
            expire_time=SimpleNamespace(seconds=self.expires),
        )


@pytest.fixture
def postgres(monkeypatch: pytest.MonkeyPatch) -> StubPostgres:
    stub = StubPostgres(expires=10_000.0)
    client = SimpleNamespace(
        postgres=stub,
        current_user=SimpleNamespace(me=lambda: SimpleNamespace(user_name="sp-123")),
    )
    monkeypatch.setattr(workspace, "client", lambda: client)
    monkeypatch.delenv("PGHOST", raising=False)
    monkeypatch.delenv("PGDATABASE", raising=False)
    lakebase.target.cache_clear()
    lakebase.tokens.cache_clear()
    return stub


def test_a_fresh_token_is_kept(postgres, monkeypatch):
    monkeypatch.setattr(lakebase.time, "time", lambda: 1_000.0)
    assert lakebase.password(ENDPOINT) == "token-1"
    assert lakebase.password(ENDPOINT) == "token-1"
    assert postgres.issued == 1


def test_a_token_is_renewed_two_minutes_before_it_runs_out(postgres, monkeypatch):
    monkeypatch.setattr(lakebase.time, "time", lambda: 1_000.0)
    lakebase.password(ENDPOINT)
    monkeypatch.setattr(lakebase.time, "time", lambda: 10_000.0 - 119)
    assert lakebase.password(ENDPOINT) == "token-2"


def test_the_address_names_the_identity_and_asks_for_ssl(postgres):
    assert lakebase.sqlalchemy_url(ENDPOINT) == (
        f"postgresql+psycopg://sp-123@{HOST}:5432/databricks_postgres?sslmode=require"
    )
    assert "sslmode=require" in lakebase.conninfo(ENDPOINT)


def test_the_runtime_stores_pg_settings_are_ignored(postgres, monkeypatch):
    """Agent Bricks binds its Runtime Store's database, which sets PGHOST."""
    monkeypatch.setenv("PGHOST", "ep-other.database.cloud.databricks.com")
    monkeypatch.setenv("PGDATABASE", "runtime_store")
    target = lakebase.target(ENDPOINT)
    assert (target.host, target.database) == (HOST, "databricks_postgres")


def test_no_endpoint_without_the_setting(monkeypatch):
    monkeypatch.delenv("LAKEBASE_ENDPOINT", raising=False)
    assert lakebase.endpoint() is None
