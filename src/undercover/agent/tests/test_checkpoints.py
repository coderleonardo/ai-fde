from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from agent import checkpoints


@pytest.fixture
def made(monkeypatch) -> Iterator[dict]:
    """Stand-ins for psycopg's pool and LangGraph's PostgresSaver, which record."""
    made: dict = {"savers": [], "setups": 0}

    class Pool:
        def __init__(self, url, **kwargs):
            made.update(url=url, **kwargs)

        @contextmanager
        def connection(self):
            class Conn:
                def execute(self, sql):
                    made["sql"] = sql

            yield Conn()

    class Saver:
        def __init__(self, pool):
            self.pool = pool
            made["savers"].append(self)

        def setup(self):
            made["setups"] += 1

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@host:5432/postgres")
    monkeypatch.setattr(checkpoints, "ConnectionPool", Pool)
    monkeypatch.setattr(checkpoints, "PostgresSaver", Saver)
    checkpoints.pool.cache_clear()
    yield made
    checkpoints.pool.cache_clear()


def test_without_supabase_progress_is_kept_in_memory(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert type(checkpoints.saver()).__name__ == "InMemorySaver"
    assert checkpoints.saver() is checkpoints.saver()


def test_on_supabase_a_pool_of_four_in_our_schema(made):
    checkpoints.saver()
    assert made["url"] == "postgresql://user:pw@host:5432/postgres"
    assert made["max_size"] == 4
    assert made["timeout"] == checkpoints.POOL_WAIT
    assert made["kwargs"]["options"] == "-c search_path=undercover"
    assert made["kwargs"]["autocommit"] is True
    assert made["kwargs"]["prepare_threshold"] is None  # works through either pooler
    assert made["sql"] == "CREATE SCHEMA IF NOT EXISTS undercover"
    assert made["setups"] == 1


def test_each_claim_run_gets_its_own_saver_on_the_one_pool(made):
    checkpoints.saver()
    checkpoints.saver()
    first, second = made["savers"][-2:]
    assert first is not second
    assert first.pool is second.pool
    assert made["setups"] == 1
