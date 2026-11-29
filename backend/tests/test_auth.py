from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from backend import auth
from backend.main import app
from backend.tests.signin import DANA, MARCUS, token

client = TestClient(app)


def me(headers: dict[str, str]):
    return client.get("/api/me", headers=headers)


def bearer(value: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {value}"}


def test_a_valid_sign_in_finds_its_handler():
    response = me(bearer(token(DANA)))
    assert response.status_code == 200
    assert response.json()["handler_id"] == "HND-01"
    assert response.json()["can_approve_over_limit"] is True
    assert me(bearer(token(MARCUS))).json()["can_approve_over_limit"] is False


def other_key_token() -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    body = {
        "email": DANA,
        "aud": "authenticated",
        "exp": datetime.now(UTC) + timedelta(hours=1),
    }
    return jwt.encode(body, key, algorithm="ES256")


@pytest.mark.parametrize(
    ("headers", "detail"),
    [
        ({}, "Sign in first"),
        (bearer("not-a-token"), "The sign-in isn't valid. Sign in again"),
        (bearer(other_key_token()), "The sign-in isn't valid. Sign in again"),
        (
            bearer(token(DANA, exp=datetime.now(UTC) - timedelta(minutes=1))),
            "The sign-in isn't valid. Sign in again",
        ),
        (bearer(token(DANA, aud="anon")), "The sign-in isn't valid. Sign in again"),
        (
            bearer(token("someone@example.com")),
            "someone@example.com isn't one of our handlers",
        ),
    ],
)
def test_anything_but_a_valid_sign_in_is_a_401(headers, detail):
    response = me(headers)
    assert response.status_code == 401
    assert response.json()["detail"] == detail


def test_a_supabase_that_cant_be_reached_is_a_503(monkeypatch):
    def down(token: str):
        raise jwt.PyJWKClientConnectionError("refused")

    monkeypatch.setattr(auth, "signing_key", down)
    assert me(bearer(token(DANA))).status_code == 503


def test_the_keys_come_from_the_projects_address(monkeypatch):
    monkeypatch.setenv("VITE_SUPABASE_URL", "https://project.supabase.co")
    auth.keys.cache_clear()
    assert auth.keys(auth.supabase_url()).uri == (
        "https://project.supabase.co/auth/v1/.well-known/jwks.json"
    )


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
    marcus = me(bearer(token(MARCUS))).json()
    assert (marcus["name"], marcus["email"]) == ("Marcus Oyelaran", MARCUS)
    priya = me(bearer(token("priya.raman@undercover.example"))).json()
    assert priya["can_approve_over_limit"] is False
