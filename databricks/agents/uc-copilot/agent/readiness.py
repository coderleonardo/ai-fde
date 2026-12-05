"""Getting an agent ready, once in its process, on its first request: the settings
app.yaml keeps in a secret scope (on_databricks/secrets.py), and its checkpoint pool.
Nothing happens at import.
"""

from functools import cache
from threading import Lock

from agent import api, checkpoints
from on_databricks import secrets

getting_ready = Lock()


def prepare(skip: frozenset[str]) -> None:
    """What every agent app here does first: fetch its secrets, except those to
    skip, and open the checkpoint pool."""
    secrets.fetch_missing(skip)
    checkpoints.saver()


def key() -> str:
    """The agent's key, fetched from its scope on the first call if the settings
    don't hold it: invocations are checked against it before the agent is ready.
    Empty if it is nowhere."""
    with getting_ready:
        fetch_secrets()
    return api.api_key()


@cache
def fetch_secrets() -> None:
    """Fetch the secrets once. A failure raises, and the next call tries again."""
    secrets.fetch_missing()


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
