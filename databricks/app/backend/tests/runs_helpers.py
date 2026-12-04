"""Starting the agent's work in the tests as a handler does, through the app, which
creates the run and hands it to the agent the tests stand in for."""

from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.signin import as_both

client = TestClient(app, headers=as_both())


def new_dispatch(concurrency: int = 1) -> dict:
    """Start a dispatch, and return its run."""
    response = client.post("/api/dispatches", json={"concurrency": concurrency})
    assert response.status_code == 202, response.json()
    return response.json()


def new_evaluation(eval_set: str, tiny: bool, concurrency: int = 1) -> dict:
    """Start an evaluation, and return its run with its copies."""
    body = {"concurrency": concurrency, "eval_set": eval_set, "tiny": tiny}
    response = client.post("/api/evaluations", json=body)
    assert response.status_code == 202, response.json()
    return response.json()


def finish(run_id: str) -> dict:
    """Finish a run as the agent does once it has worked its claims."""
    return client.post(f"/api/runs/{run_id}/finish").json()
