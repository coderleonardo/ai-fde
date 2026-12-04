"""Lakebase, Databricks' managed Postgres: where a connection goes, as whom, and the
password it opens with.

LAKEBASE_ENDPOINT names the compute (projects/<project>/branches/<branch>/endpoints/
<endpoint>). The role is the identity's own user name: the service principal's client
id when deployed, the developer's email on a laptop. The password is an OAuth token
for that identity. A token lasts an hour and is checked only when a connection opens,
so one is kept and renewed two minutes before it runs out, as Databricks' own Lakebase
plugin does.
"""

import os
import time
from dataclasses import dataclass
from functools import cache
from threading import Lock
from urllib.parse import quote

from on_databricks import workspace

DATABASE = "databricks_postgres"
PORT = 5432
RENEW_BEFORE = 120  # seconds before a token runs out that a new one is fetched


def endpoint() -> str | None:
    """The Lakebase compute in LAKEBASE_ENDPOINT, or none."""
    return os.getenv("LAKEBASE_ENDPOINT") or None


@dataclass(frozen=True)
class Target:
    host: str
    user: str
    database: str


@cache
def target(name: str) -> Target:
    """Where the endpoint is and who connects. When Databricks Apps injected PGHOST
    for the app's database resource, it must be the same compute."""
    client = workspace.client()
    status = client.postgres.get_endpoint(name=name).status
    host = status.hosts.host if status and status.hosts else None
    if not host:
        raise RuntimeError(f"Lakebase endpoint {name} has no host yet")
    injected = os.getenv("PGHOST")
    if injected and injected != host:
        raise RuntimeError(f"PGHOST {injected} isn't LAKEBASE_ENDPOINT {name} ({host})")
    user = client.current_user.me().user_name
    if not user:
        raise RuntimeError("Can't tell who is connecting to Lakebase")
    return Target(host=host, user=user, database=os.getenv("PGDATABASE", DATABASE))


class Tokens:
    """One endpoint's current token, renewed when it is about to run out."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.lock = Lock()
        self.token = ""
        self.expires = 0.0

    def current(self) -> str:
        with self.lock:
            if time.time() >= self.expires - RENEW_BEFORE:
                credential = workspace.client().postgres.generate_database_credential(
                    endpoint=self.name
                )
                if not credential.token or credential.expire_time is None:
                    raise RuntimeError(f"Lakebase gave no token for {self.name}")
                self.token = credential.token
                self.expires = float(credential.expire_time.seconds)
            return self.token


@cache
def tokens(name: str) -> Tokens:
    return Tokens(name)


def password(name: str) -> str:
    """A token to open a connection to the endpoint with."""
    return tokens(name).current()


def sqlalchemy_url(name: str) -> str:
    """The endpoint's address for SQLAlchemy, without a password, which each new
    connection gets from password()."""
    found = target(name)
    return (
        f"postgresql+psycopg://{quote(found.user, safe='')}@{found.host}:{PORT}/"
        f"{found.database}?sslmode=require"
    )


def conninfo(name: str) -> str:
    """The endpoint's address for psycopg, without a password."""
    found = target(name)
    return (
        f"host={found.host} port={PORT} dbname={found.database} "
        f"user={found.user} sslmode=require"
    )
