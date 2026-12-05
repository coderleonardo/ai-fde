"""Settings kept in a Databricks secret scope.

app.yaml names each one in a setting DATABRICKS_SECRET_<NAME> holding `<scope>/<key>`,
and the app fetches its value into <NAME> as its own identity, which needs READ on the
scope. A setting that already has a value, from .env on the laptop, isn't fetched.
"""

import base64
import os
import re

from on_databricks import workspace

SECRET = re.compile(r"DATABRICKS_SECRET_(?P<setting>\w+)")


def named() -> dict[str, str]:
    """Each setting kept in a secret scope, with its `scope/key`."""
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


def fetch_missing(skip: frozenset[str] = frozenset()) -> None:
    """Fetch every setting kept in a secret scope that has no value yet, except those
    to skip."""
    for setting, where in named().items():
        if setting not in skip and not os.getenv(setting):
            fetch(setting, where)
