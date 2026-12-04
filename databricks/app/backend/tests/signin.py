"""Signing in for the tests, as Databricks' proxy and the app's hand-over do it.

A handler's request carries X-Forwarded-Email, as the proxy sets it; the Copilot's
carries a hand-over signed with the tests' own secret, which conftest.py gives the
backend.
"""

from datetime import UTC, datetime, timedelta

import jwt

from backend import handover

DANA = "dana.whitfield@undercover.example"
MARCUS = "marcus.oyelaran@undercover.example"
PRIYA = "priya.raman@undercover.example"

API_KEY = "the-tests-own-agent-key-of-32-chars-or-more"
SIGN_IN_SECRET = "the-tests-own-sign-in-secret-of-32-chars-or-more"  # noqa: S105


def token(email: str = DANA, **claims: object) -> str:
    """A hand-over as the app mints one for the Copilot, for the email given; claims
    override its own, to make a bad one."""
    body = {
        "email": email,
        "aud": handover.AUDIENCE,
        "exp": datetime.now(UTC) + timedelta(minutes=30),
        **claims,
    }
    return jwt.encode(body, SIGN_IN_SECRET, algorithm=handover.ALGORITHM)


def as_handler(email: str = DANA) -> dict[str, str]:
    """The headers of a request from a signed-in handler, through the proxy."""
    return {"X-Forwarded-Email": email}


def as_copilot(email: str = DANA) -> dict[str, str]:
    """The headers of a request the Copilot makes for a handler."""
    return {"X-UnderCover-Sign-In": token(email)}


def as_agent() -> dict[str, str]:
    """The headers of a request from the agent's side."""
    return {"X-API-Key": API_KEY}


def as_both(email: str = DANA) -> dict[str, str]:
    """The headers of a test that plays the agent and a signed-in handler at once."""
    return {**as_agent(), **as_handler(email)}
