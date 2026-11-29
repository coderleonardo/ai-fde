"""A stand-in for the agent's service in the end-to-end tests.

It records what the backend hands it, the path and the body, and does nothing else,
so no test reaches the service that `npm run dev` starts, or a model.
"""

import sys

import uvicorn
from fastapi import FastAPI, Request

app = FastAPI(title="Agent stand-in")
calls: list[dict] = []


@app.post("/{path:path}", status_code=202)
async def record(request: Request) -> dict[str, str]:
    """Record a call from the backend."""
    calls.append({"path": request.url.path, "body": await request.json()})
    return {"recorded": request.url.path}


@app.get("/calls")
def list_calls() -> list[dict]:
    """The calls the backend has made, in order."""
    return calls


if __name__ == "__main__":
    uvicorn.run(app, port=int(sys.argv[1]))
