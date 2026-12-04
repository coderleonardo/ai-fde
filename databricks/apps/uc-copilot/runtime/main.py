"""The UnderCover Copilot's Agent Bricks app, behind DurableAgentServer."""

import os

import uvicorn

from agent.copilot.agentbricks import build

app = build()


def main() -> None:
    uvicorn.run("runtime.main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")))  # noqa: S104  the app's proxy is in front
