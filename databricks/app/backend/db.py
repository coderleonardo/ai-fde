"""The database: Lakebase when LAKEBASE_ENDPOINT is set, otherwise a SQLite file."""

import json
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from functools import cache
from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy import Connection, Engine, NullPool, Table, create_engine, event, select

from backend.paths import BACKEND
from backend.tables import settings
from on_databricks import lakebase

DEFAULT_DB = BACKEND / "undercover.db"
POOL_SIZE = 4
POOL_WAIT = 300  # seconds a request waits for a connection when 25 claim agents call


def schema() -> str:
    """The app's own schema in Lakebase, from LAKEBASE_SCHEMA: the one its service
    principal creates and owns."""
    return os.getenv("LAKEBASE_SCHEMA", "undercover")


def sqlite_url() -> str:
    """The SQLite file in UNDERCOVER_DB, or the default beside the backend."""
    return f"sqlite:///{os.getenv('UNDERCOVER_DB', str(DEFAULT_DB))}"


@cache
def lakebase_engine(endpoint: str, in_schema: str) -> Engine:
    """At most 4 connections to Lakebase, in our schema, each opened with a current
    token."""
    built = create_engine(
        lakebase.sqlalchemy_url(endpoint),
        pool_size=POOL_SIZE,
        max_overflow=0,
        pool_timeout=POOL_WAIT,
        pool_pre_ping=True,
        connect_args={"options": f"-c search_path={in_schema}"},
    )

    @event.listens_for(built, "do_connect")
    def with_token(dialect, record, cargs, cparams) -> None:  # noqa: ARG001
        cparams["password"] = lakebase.password(endpoint)

    return built


@cache
def sqlite_engine(url: str) -> Engine:
    return create_engine(url, poolclass=NullPool)


def engine() -> Engine:
    """The engine for the database in the environment."""
    endpoint = lakebase.endpoint()
    if endpoint:
        return lakebase_engine(endpoint, schema())
    return sqlite_engine(sqlite_url())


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
