from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from agent import checkpoints
from on_databricks import lakebase

ENDPOINT = "projects/undercover/branches/dev/endpoints/primary"


@pytest.fixture
def made(monkeypatch) -> Iterator[dict]:
    """Stand-ins for psycopg's pool and LangGraph's PostgresSaver, which record."""
    made: dict = {"savers": [], "setups": 0}

    class Pool:
        def __init__(self, conninfo, **kwargs):
            made.update(conninfo=conninfo, **kwargs)

        @contextmanager
        def connection(self):
            class Conn:
                def execute(self, query):
                    made["sql"] = query.as_string()

            yield Conn()

    class Saver:
        def __init__(self, pool):
            self.pool = pool
            made["savers"].append(self)

        def setup(self):
            made["setups"] += 1

    monkeypatch.setenv("LAKEBASE_ENDPOINT", ENDPOINT)
    monkeypatch.delenv("LAKEBASE_SCHEMA", raising=False)
    monkeypatch.setattr(lakebase, "conninfo", lambda endpoint: f"host=of-{endpoint}")
    monkeypatch.setattr(checkpoints, "ConnectionPool", Pool)
    monkeypatch.setattr(checkpoints, "PostgresSaver", Saver)
    checkpoints.lakebase_pool.cache_clear()
    yield made
    checkpoints.lakebase_pool.cache_clear()


def test_without_lakebase_progress_is_kept_in_memory(monkeypatch):
    monkeypatch.delenv("LAKEBASE_ENDPOINT", raising=False)
    assert type(checkpoints.saver()).__name__ == "InMemorySaver"
    assert checkpoints.saver() is checkpoints.saver()


def test_on_lakebase_a_pool_of_four_in_the_agents_schema(made):
    checkpoints.saver()
    assert made["conninfo"] == f"host=of-{ENDPOINT}"
    assert made["connection_class"] is checkpoints.LakebaseConnection
    assert made["max_size"] == 4
    assert made["timeout"] == checkpoints.POOL_WAIT
    assert made["check"] is checkpoints.alive  # survives scale to zero
    assert made["max_idle"] < 300  # closes before the compute suspends
    assert made["kwargs"]["options"] == "-c search_path=undercover_agent"
    assert made["kwargs"]["autocommit"] is True
    assert made["sql"] == 'CREATE SCHEMA IF NOT EXISTS "undercover_agent"'
    assert made["setups"] == 1


def test_the_copilot_keeps_to_its_own_schema(made, monkeypatch):
    monkeypatch.setenv("LAKEBASE_SCHEMA", "undercover_copilot")
    checkpoints.saver()
    assert made["kwargs"]["options"] == "-c search_path=undercover_copilot"


def test_each_connection_opens_with_a_current_token(monkeypatch):
    opened = {}

    def connect(cls, conninfo="", **kwargs):
        opened.update(conninfo=conninfo, **kwargs)
        return "a connection"

    monkeypatch.setenv("LAKEBASE_ENDPOINT", ENDPOINT)
    monkeypatch.setattr(lakebase, "password", lambda endpoint: f"token-for-{endpoint}")
    monkeypatch.setattr(
        checkpoints.Connection, "connect", classmethod(connect), raising=True
    )
    assert checkpoints.LakebaseConnection.connect("host=h") == "a connection"
    assert opened == {"conninfo": "host=h", "password": f"token-for-{ENDPOINT}"}


def test_each_claim_run_gets_its_own_saver_on_the_one_pool(made):
    checkpoints.saver()
    checkpoints.saver()
    first, second = made["savers"][-2:]
    assert first is not second
    assert first.pool is second.pool
    assert made["setups"] == 1


def test_a_connection_is_tested_before_its_handed_out():
    """A dead one raises, and the pool opens a new one in its place."""
    ran = []
    conn = SimpleNamespace(execute=ran.append)
    checkpoints.alive(conn)  # pyright: ignore[reportArgumentType]
    assert ran == [""]
