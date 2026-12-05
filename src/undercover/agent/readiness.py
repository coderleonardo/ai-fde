"""Getting the agent ready, once in its process, on its first request.

On Runtime's platform version V2 every session starts from one snapshot taken after
import, so nothing may happen at import: a key fetched or a connection opened then
would be shared by every session.
"""

import os
import random
import re
from functools import cache
from threading import Lock

from bedrock_agentcore.identity.auth import requires_api_key

from agent import api, checkpoints

# The deployment names each credential's provider in AgentCore Identity in a setting
# AGENTCORE_CREDENTIAL_<NAME>_NAME; the agent fetches its value into <NAME>.
CREDENTIAL = re.compile(r"AGENTCORE_CREDENTIAL_(?P<setting>\w+)_NAME")

getting_ready = Lock()


def credentials() -> dict[str, str]:
    """Each setting the deployment holds in AgentCore Identity, with its provider."""
    return {
        found["setting"]: provider
        for name, provider in os.environ.items()
        if (found := CREDENTIAL.fullmatch(name))
    }


def on_runtime() -> bool:
    """Whether the agent runs on AgentCore Runtime, which gives it its credentials."""
    return bool(credentials())


def fetch(setting: str, provider: str) -> None:
    """Fetch a credential's value from AgentCore Identity into its setting.

    The decorator reads the token Runtime sends with the request, so this runs on the
    request's own thread."""

    @requires_api_key(provider_name=provider)
    def value(*, api_key: str) -> str:
        return api_key

    os.environ[setting] = value()  # pyright: ignore[reportCallIssue]  the decorator gives api_key


def prepare(skip: frozenset[str]) -> None:
    """What every AgentCore app here does first: reseed the random numbers, which
    every session's snapshot shares; fetch the credentials on Runtime, except those
    to skip; and open the checkpoint pool."""
    random.seed()
    for setting, provider in credentials().items():
        if setting not in skip:
            fetch(setting, provider)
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
