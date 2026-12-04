import httpx
import pytest

from agent import api


def test_a_call_returns_the_reply():
    assert api.get_claim("CLM-1001")["claim_id"] == "CLM-1001"


def test_a_refused_call_raises_with_the_status_and_reason():
    with pytest.raises(api.Refused) as refusal:
        api.get_claim("CLM-9999")
    assert refusal.value.status == 404
    assert str(refusal.value) == "Refused (404): No claim CLM-9999"


def test_the_backend_url_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("UNDERCOVER_API", "http://backend.example:9000")
    assert api.base_url() == "http://backend.example:9000"
    monkeypatch.delenv("UNDERCOVER_API")
    assert api.base_url() == "http://127.0.0.1:8000"


def test_the_claim_agents_client_cant_reach_scores_rounds_or_decisions():
    """The claim agent reaches the backend only through agent/api.py, which has no
    way to the scoreboard, the improver's rounds or the handlers' decisions."""
    names = {name for name in dir(api) if not name.startswith("_")}
    forbidden = ("evaluation_result", "score", "round", "handler_decision", "grade")
    assert not [n for n in names if any(word in n for word in forbidden)]
    assert "list_evaluations" not in names
    assert "get_evaluation" not in names


def test_every_request_carries_the_key_read_as_it_is_sent(monkeypatch):
    sent: list[str | None] = []

    def record(request: httpx.Request) -> httpx.Response:
        sent.append(request.headers.get("X-API-Key"))
        return httpx.Response(200, json={})

    transport = httpx.MockTransport(record)
    monkeypatch.setattr(
        api, "client", lambda: httpx.Client(base_url="http://b", transport=transport)
    )
    monkeypatch.setenv("UNDERCOVER_API_KEY", "set-after-import")
    api.get_claim("CLM-1001")
    assert sent == ["set-after-import"]
