"""Running on the laptop, under `agentbricks dev` or `databricks apps run-local`.

Both run an app with the Databricks CLI's sign-in, which a deployed app never has. A
local run reads the folder's .env over what app.yaml says, so it works on the Lakebase
dev branch with local keys and local addresses, never on production.
"""

import os
from pathlib import Path

from dotenv import load_dotenv


def running_locally() -> bool:
    return os.getenv("DATABRICKS_AUTH_TYPE") == "databricks-cli"


def use_dotenv(folder: Path) -> None:
    """On the laptop, let the folder's .env win over app.yaml."""
    if running_locally():
        load_dotenv(folder / ".env", override=True)
