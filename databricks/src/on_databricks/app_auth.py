"""Calling another Databricks App: its proxy lets a request through only with an
OAuth token, here for whoever runs the code, which needs CAN_USE on the app called.
The proxy takes the Authorization header for itself, so anything else a call carries
goes in headers of its own."""

from on_databricks import workspace


def headers() -> dict[str, str]:
    """The Authorization header for a call to another app."""
    return workspace.client().config.authenticate()
