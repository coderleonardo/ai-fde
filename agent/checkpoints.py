"""The claim agents' saved progress: on Supabase, or in memory without it."""

import os
from functools import cache

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

SCHEMA = "undercover"
POOL_SIZE = 4
POOL_WAIT = 300  # seconds a claim agent waits for a connection before it fails

Pool = ConnectionPool[Connection[DictRow]]


@cache
def pool(url: str) -> Pool:
    """The process's one pool on Supabase, in our schema, with the tables set up."""
    connections: Pool = ConnectionPool(
        url,
        min_size=1,
        max_size=POOL_SIZE,
        timeout=POOL_WAIT,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
            "options": f"-c search_path={SCHEMA}",
        },
    )
    with connections.connection() as conn:
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    PostgresSaver(connections).setup()
    return connections


@cache
def in_memory() -> InMemorySaver:
    """The saved progress of every claim in this process, without Supabase."""
    return InMemorySaver()


def saver() -> BaseCheckpointSaver:
    """A saver for one claim run: its own on the shared pool, or the one in memory.

    PostgresSaver holds a lock around every read and write, so claim agents sharing
    one would take turns.
    """
    url = os.getenv("DATABASE_URL")
    return PostgresSaver(pool(url)) if url else in_memory()


def clear(thread_id: str) -> None:
    """Delete everything saved on a claim's thread."""
    saver().delete_thread(thread_id)
