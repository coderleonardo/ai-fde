"""A stand-in for the agent's AgentCore app in the end-to-end tests.

It records each payload the backend sends and takes the work, doing nothing else,
so no test reaches the agent that `npm run dev` starts, or a model.
"""

import sys

import uvicorn
from fastapi import FastAPI, Request

app = FastAPI(title="Agent stand-in")
calls: list[dict] = []


@app.post("/invocations")
async def invoke(request: Request) -> dict[str, bool]:
    """Record a payload from the backend and take its work."""
    calls.append(await request.json())
    return {"accepted": True}


@app.get("/ping")
def ping() -> dict[str, str]:
    return {"status": "Healthy"}


@app.get("/calls")
def list_calls() -> list[dict]:
    """The payloads the backend has sent, in order."""
    return calls


if __name__ == "__main__":
    uvicorn.run(app, port=int(sys.argv[1]))
