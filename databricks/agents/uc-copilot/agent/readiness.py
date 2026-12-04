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
