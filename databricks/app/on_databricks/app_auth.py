"""Calling another Databricks App: its proxy lets a request through only with an
OAuth token, here for whoever runs the code, which needs CAN_USE on the app called.
The proxy takes the Authorization header for itself, so anything else a call carries
goes in headers of its own."""

import os

from on_databricks import workspace


def headers() -> dict[str, str]:
    """The Authorization header for a call to another app."""
    return workspace.client().config.authenticate()


def url_of(app: str) -> str | None:
    """Another app's address in this workspace, once deployed: this app's own address
    with the other's name, as every app's is https://<name>-<workspace id>.<domain>.
    None off Databricks."""
    own_url, own_name = (
        os.getenv("DATABRICKS_APP_URL"),
        os.getenv("DATABRICKS_APP_NAME"),
    )
    if not own_url or not own_name or not own_url.startswith(f"https://{own_name}-"):
        return None
    return own_url.replace(f"https://{own_name}-", f"https://{app}-", 1).rstrip("/")


def address(setting: str, app: str, default: str) -> str:
    """Where another app is: the setting, when set (the laptop's .env sets it), or the
    app's address on Databricks, or the default."""
    return os.getenv(setting) or url_of(app) or default
