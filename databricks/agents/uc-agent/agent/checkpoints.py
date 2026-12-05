"""The agents' saved progress: in Lakebase, in this app's own schema, or in memory
without LAKEBASE_ENDPOINT."""

import os
from functools import cache
from typing import Any, Self

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import Connection, sql
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

from on_databricks import lakebase

POOL_SIZE = 4
POOL_WAIT = 300  # seconds a claim agent waits for a connection before it fails
MAX_IDLE = 240  # seconds: idle connections close before the compute's 5-minute suspend

Pool = ConnectionPool[Connection[DictRow]]


class LakebaseConnection(Connection[DictRow]):
    """A connection that opens with a current Lakebase token as its password."""

    @classmethod
    def connect(cls, conninfo: str = "", **kwargs: Any) -> Self:  # pyright: ignore[reportIncompatibleMethodOverride]
        endpoint = lakebase.endpoint()
        if endpoint is None:
            raise RuntimeError("LAKEBASE_ENDPOINT isn't set")
        return super().connect(conninfo, password=lakebase.password(endpoint), **kwargs)


def schema() -> str:
    """This app's own schema, from LAKEBASE_SCHEMA: the one its service principal
    creates and owns."""
    return os.getenv("LAKEBASE_SCHEMA", "undercover_agent")


def alive(conn: Connection[DictRow]) -> None:
    """Raise if the connection is dead, so the pool replaces it before handing it out.
    Lakebase scales to zero, and a suspended compute ends every connection. This is
    psycopg_pool's own check for an autocommit connection."""
    conn.execute("")


@cache
def lakebase_pool(endpoint: str, in_schema: str) -> Pool:
    """The process's one pool on Lakebase, in our schema, with the tables set up."""
    connections: Pool = ConnectionPool(
        lakebase.conninfo(endpoint),
        connection_class=LakebaseConnection,
        min_size=1,
        max_size=POOL_SIZE,
        timeout=POOL_WAIT,
        check=alive,
        max_idle=MAX_IDLE,
        kwargs={
            "autocommit": True,
            "row_factory": dict_row,
            "options": f"-c search_path={in_schema}",
        },
    )
    with connections.connection() as conn:
        conn.execute(
            sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(in_schema))
        )
    PostgresSaver(connections).setup()
    return connections


def pool() -> Pool | None:
    """The pool on Lakebase, when LAKEBASE_ENDPOINT is set."""
    endpoint = lakebase.endpoint()
    return lakebase_pool(endpoint, schema()) if endpoint else None


@cache
def in_memory() -> InMemorySaver:
    """The saved progress of every claim in this process, without Lakebase."""
    return InMemorySaver()


def saver() -> BaseCheckpointSaver:
    """A saver for one claim run: its own on the shared pool, or the one in memory.

    PostgresSaver holds a lock around every read and write, so claim agents sharing
    one would take turns.
    """
    connections = pool()
    return PostgresSaver(connections) if connections else in_memory()
