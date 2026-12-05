import asyncio
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from agent import mcp_calls
from agent.direct import DirectRoute
from agent.refusals import ToolRefused

from context.server import build_server

REAL_CALL = mcp_calls.call  # the conftest sends calls to a stand-in; these go over HTTP


@pytest.fixture(autouse=True)
def over_http(monkeypatch):
    monkeypatch.setattr(mcp_calls, "call", REAL_CALL)


@pytest.fixture(scope="module")
def context_url():
    """The context layer, served over HTTP on a free port, as npm run dev serves it."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    app = build_server(None).streamable_http_app()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    served = uvicorn.Server(config)
    thread = threading.Thread(target=served.run, daemon=True)
    thread.start()
    while not served.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/mcp"
    served.should_exit = True
    thread.join()


def test_a_tool_is_called_over_streamable_http(context_url):
    text = mcp_calls.call(context_url, "get_plan", {"plan": "economy"}, None)
    assert json.loads(text)["plan"]["deductible"] == 100


def test_an_error_result_is_a_refusal(context_url):
    with pytest.raises(ToolRefused, match="No section 99 in the wording"):
        mcp_calls.call(
            context_url, "read_section", {"document": "wording", "number": 99}, None
        )


def test_the_direct_route_reads_the_context_layer(context_url):
    found = DirectRoute(context_url).look_up("lookup_term", {"term": "unattended"})
    assert found["file"] == "glossary.yaml"


def test_the_calls_leave_the_threads_loop_alone(context_url, monkeypatch):
    def untouched(loop):
        raise AssertionError("a call set the thread's event loop")

    monkeypatch.setattr(asyncio.events, "set_event_loop", untouched)
    mcp_calls.call(context_url, "get_claim_rules", {}, None)


class Recording(httpx.Auth):
    """An auth that keeps each request it was asked to sign."""

    def __init__(self) -> None:
        self.signed: list[str] = []

    def auth_flow(self, request: httpx.Request):
        self.signed.append(request.method)
        yield request


def test_a_call_is_signed_with_the_auth_given(context_url):
    auth = Recording()
    mcp_calls.call(context_url, "get_claim_rules", {}, auth)
    assert "POST" in auth.signed
