import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from fastapi.testclient import TestClient

from backend import auth
from backend.main import app
from backend.tests.signin import API_KEY, as_agent, as_handler

client = TestClient(app)
STEP = "/api/claims/CLM-1001/steps"
GUARDS = {auth.the_agent, auth.agent_or_handler, auth.signed_in}


def step(headers: dict[str, str]):
    return client.post(
        STEP, json={"kind": "note", "text": "A step", "detail": {}}, headers=headers
    )


def test_an_agent_route_needs_the_right_key():
    assert step({}).status_code == 401
    assert step({"X-API-Key": "a-wrong-key"}).status_code == 401
    assert step({"X-API-Key": API_KEY + "x"}).status_code == 401
    assert step(as_handler()).status_code == 401
    assert step(as_agent()).status_code == 200


def test_a_shared_read_takes_the_key_or_a_handler():
    claim = "/api/claims/CLM-1001"
    assert client.get(claim, headers=as_agent()).status_code == 200
    assert client.get(claim, headers=as_handler()).status_code == 200
    response = client.get(claim)
    assert response.status_code == 401
    assert response.json()["detail"] == "Sign in first"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/api/claims/CLM-1001/sign-off", None),
        ("post", "/api/dispatches", {"concurrency": 1}),
        ("put", "/api/settings", {}),
        ("get", "/api/settings", None),
    ],
)
def test_the_key_never_stands_in_for_a_handler(method, path, body, agent_calls):
    response = client.request(method, path, json=body, headers=as_agent())
    assert response.status_code == 401
    assert agent_calls == []


def test_without_a_key_set_the_agent_is_refused_and_handlers_carry_on(monkeypatch):
    monkeypatch.delenv("UNDERCOVER_API_KEY")
    with TestClient(app) as started:
        assert started.get("/api/health").status_code == 200
        assert started.get("/api/claims", headers=as_handler()).status_code == 200
        assert step(as_agent()).status_code == 401
        assert step({"X-API-Key": ""}).status_code == 401


def guards(context) -> set:
    found = set()
    pending = [context.dependant]
    while pending:
        dependant = pending.pop()
        found.add(dependant.call)
        pending.extend(dependant.dependencies)
    return found & GUARDS


def test_every_route_but_health_has_a_guard():
    routes = [
        context
        for context in iter_route_contexts(app.routes)
        if isinstance(context.original_route, APIRoute)
    ]
    operations = [op for path in app.openapi()["paths"].values() for op in path]
    assert len(routes) == len(operations)
    unguarded = [context.path for context in routes if not guards(context)]
    assert unguarded == ["/api/health"]
