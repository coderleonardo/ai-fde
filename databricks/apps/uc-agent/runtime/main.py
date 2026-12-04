"""The UnderCover Agent's Agent Bricks app: the claim agent, the dispatcher and the
improver behind DurableAgentServer."""

import os

import uvicorn

from agent.agentbricks import build

app = build()


def main() -> None:
    uvicorn.run("runtime.main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")))  # noqa: S104  the app's proxy is in front
