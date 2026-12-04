"""The workspace, as whoever runs the code: the app's service principal when deployed
(Databricks Apps put its credentials in the environment), the developer's profile on a
laptop (DATABRICKS_CONFIG_PROFILE)."""

from functools import cache

from databricks.sdk import WorkspaceClient


@cache
def client() -> WorkspaceClient:
    """The process's one workspace client, which renews its own OAuth tokens."""
    return WorkspaceClient()
