"""The database: Supabase when DATABASE_URL is set, otherwise a SQLite file."""

import json
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy import Connection, Engine, NullPool, Table, create_engine, select

from backend.tables import settings

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "backend" / "undercover.db"
SCHEMA = "undercover"
POOL_SIZE = 4
POOL_WAIT = 300  # seconds a request waits for a connection when 25 claim agents call


def database_url() -> str:
    """Supabase from DATABASE_URL, or the SQLite file in UNDERCOVER_DB."""
    url = os.getenv("DATABASE_URL")
    if url:
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return f"sqlite:///{os.getenv('UNDERCOVER_DB', str(DEFAULT_DB))}"


def on_lambda() -> bool:
    """Whether the backend runs on AWS Lambda, which sets AWS_LAMBDA_FUNCTION_NAME."""
    return "AWS_LAMBDA_FUNCTION_NAME" in os.environ


@cache
def engine_for(url: str, per_request: bool) -> Engine:
    """One engine per database: at most 4 connections to Postgres, in our schema.

    On Lambda, each copy of the function opens a connection for each request and
    keeps none, through Supabase's transaction pooler, which takes no prepared
    statements and may move each transaction to another server connection: so the
    schema goes into each statement, not into the connection's search_path.
    """
    if url.startswith("sqlite"):
        return create_engine(url, poolclass=NullPool)
    if per_request:
        return create_engine(
            url,
            poolclass=NullPool,
            connect_args={"prepare_threshold": None},
            execution_options={"schema_translate_map": {None: SCHEMA}},
        )
    return create_engine(
        url,
        pool_size=POOL_SIZE,
        max_overflow=0,
        pool_timeout=POOL_WAIT,
        pool_pre_ping=True,
        connect_args={"options": f"-c search_path={SCHEMA}"},
    )


def engine() -> Engine:
    """The engine for the database in the environment."""
    return engine_for(database_url(), on_lambda())


def get_db() -> Iterator[Connection]:
    """Open the database for one request. What isn't committed is rolled back."""
    with engine().connect() as conn:
        yield conn


Db = Annotated[Connection, Depends(get_db)]


def setting(db: Connection, key: str) -> str:
    """Read one stored setting."""
    return db.execute(
        select(settings.c.value).where(settings.c.key == key)
    ).scalar_one()


def record(db: Connection, table: Table, value: str) -> dict:
    """Read one JSON record by its id, or raise a 404."""
    key = table.primary_key.columns.values()[0]
    data = db.execute(select(table.c.data).where(key == value)).scalar_one_or_none()
    if data is None:
        raise HTTPException(404, f"No {key.name} {value}")
    return json.loads(data)


def now() -> str:
    """The current time in UTC, to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")
