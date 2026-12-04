"""Getting an agent ready, once in its process, on its first request: its secrets
from a Databricks secret scope, and its checkpoint pool.

The deployment names each secret in a setting DATABRICKS_SECRET_<NAME> holding
`<scope>/<key>`; the agent fetches its value into <NAME>, as the app's service
principal, which needs READ on the scope. Nothing happens at import.
"""

import base64
import os
import re
from functools import cache
from threading import Lock

from agent import api, checkpoints
from on_databricks import workspace

SECRET = re.compile(r"DATABRICKS_SECRET_(?P<setting>\w+)")

getting_ready = Lock()


def secrets() -> dict[str, str]:
    """Each setting the deployment holds in a secret scope, with its `scope/key`."""
    return {
        found["setting"]: where
        for name, where in os.environ.items()
        if (found := SECRET.fullmatch(name))
    }


def fetch(setting: str, where: str) -> None:
    """Fetch a secret's value from its scope into its setting."""
    scope, key = where.split("/", 1)
    value = workspace.client().secrets.get_secret(scope=scope, key=key).value or ""
    os.environ[setting] = base64.b64decode(value).decode()


def prepare(skip: frozenset[str]) -> None:
    """What every agent app here does first: fetch its secrets, except those to
    skip, and open the checkpoint pool."""
    for setting, where in secrets().items():
        if setting not in skip:
            fetch(setting, where)
    checkpoints.saver()


def ready() -> None:
    """Get the claim agent ready once, before its first answer. A failure raises,
    and the next request tries again."""
    with getting_ready:
        get_ready()


@cache
def get_ready() -> None:
    """Prepare, then check the agent has its key."""
    prepare(frozenset())
    if not api.api_key():
        raise RuntimeError("UNDERCOVER_API_KEY is missing from the environment")
