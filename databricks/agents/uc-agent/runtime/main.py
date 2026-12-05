"""The UnderCover Agent's Agent Bricks app: the claim agent, the dispatcher and the
improver behind DurableAgentServer. Under `agentbricks dev` the folder's .env wins
over app.yaml."""

import os
from pathlib import Path

import uvicorn

from on_databricks import local

local.use_dotenv(Path(__file__).parents[1])

from agent.agentbricks import build  # noqa: E402  after .env, as it reads settings

app = build()


def main() -> None:
    port = int(os.getenv("DATABRICKS_APP_PORT") or os.getenv("PORT", "8000"))
    uvicorn.run("runtime.main:app", host="0.0.0.0", port=port)  # noqa: S104  the app's proxy is in front
