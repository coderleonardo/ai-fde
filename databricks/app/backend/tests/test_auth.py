from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from backend import handover
from backend.main import app
from backend.tests.signin import DANA, MARCUS, as_copilot, as_handler, token

client = TestClient(app)
INVALID = "The Copilot's sign-in isn't valid"


def me(headers: dict[str, str]):
    return client.get("/api/me", headers=headers)


def handed_over(value: str) -> dict[str, str]:
    return {"X-UnderCover-Sign-In": value}


def test_the_proxys_email_finds_its_handler():
    response = me(as_handler(DANA))
    assert response.status_code == 200
    assert response.json()["handler_id"] == "HND-01"
    assert response.json()["can_approve_over_limit"] is True
    assert me(as_handler(MARCUS)).json()["can_approve_over_limit"] is False


def test_a_hand_over_acts_as_its_handler():
    assert me(as_copilot(MARCUS)).json()["email"] == MARCUS


def test_a_hand_over_wins_over_the_proxys_email():
    """A call from the Copilot's app names that app in X-Forwarded-Email; the
    hand-over says whose call it is."""
    headers = {**as_handler("copilot-app@databricks"), **as_copilot(DANA)}
    assert me(headers).json()["email"] == DANA


def other_secret_token() -> str:
    body = {
        "email": DANA,
        "aud": handover.AUDIENCE,
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    return jwt.encode(body, "some-other-secret-of-32-chars-or-more", "HS256")


@pytest.mark.parametrize(
    ("headers", "detail"),
    [
        ({}, "Sign in first"),
        (handed_over("not-a-token"), INVALID),
        (handed_over(other_secret_token()), INVALID),
        (
            handed_over(token(DANA, exp=datetime.now(UTC) - timedelta(minutes=1))),
            INVALID,
        ),
        (handed_over(token(DANA, aud="someone-else")), INVALID),
        (
            as_handler("someone@example.com"),
            "someone@example.com isn't one of our handlers",
        ),
    ],
)
def test_anything_but_a_valid_sign_in_is_a_401(headers, detail):
    response = me(headers)
    assert response.status_code == 401
    assert response.json()["detail"] == detail


def test_a_hand_over_without_the_secret_set_is_a_503(monkeypatch):
    monkeypatch.delenv("UNDERCOVER_SIGN_IN_SECRET")
    assert me(handed_over("anything")).status_code == 503


def test_a_minted_hand_over_names_its_handler():
    assert handover.email_of(handover.mint(MARCUS)) == MARCUS


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/api/dispatches"),
        ("post", "/api/evaluations"),
        ("post", "/api/claims/CLM-1001/run"),
        ("post", "/api/claims/CLM-1001/sign-off"),
    ],
)
def test_every_handler_action_needs_a_sign_in(method, path, agent_calls):
    response = getattr(client, method)(
        path, json={"concurrency": 3, "eval_set": "evaluation", "tiny": True}
    )
    assert response.status_code == 401
    assert agent_calls == []


def test_the_handlers_seed_with_their_emails_and_who_can_sign_off():
    marcus = me(as_handler(MARCUS)).json()
    assert (marcus["name"], marcus["email"]) == ("Marcus Oyelaran", MARCUS)
    priya = me(as_handler("priya.raman@undercover.example")).json()
    assert priya["can_approve_over_limit"] is False


def test_a_second_forwarded_email_is_refused():
    """A caller's own X-Forwarded-Email beside the proxy's is a forgery."""
    response = client.get(
        "/api/me",
        headers=[
            ("X-Forwarded-Email", "forged@example.com"),
            ("X-Forwarded-Email", DANA),
        ],
    )
    assert response.status_code == 401
