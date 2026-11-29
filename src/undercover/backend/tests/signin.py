"""Signing in for the tests: tokens signed with a key of the tests' own.

The fixture in conftest.py hands the backend this key's public half in place of the
Supabase project's, so no test reaches Supabase.
"""

from datetime import UTC, datetime, timedelta

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

DANA = "dana.whitfield@undercover.example"
MARCUS = "marcus.oyelaran@undercover.example"
PRIYA = "priya.raman@undercover.example"

API_KEY = "the-tests-own-agent-key-of-32-chars-or-more"

PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())
PUBLIC_KEY = PRIVATE_KEY.public_key()


def token(email: str = DANA, **claims: object) -> str:
    """A sign-in token as Supabase Auth issues one, for the email given."""
    body = {
        "sub": email,
        "email": email,
        "aud": "authenticated",
        "exp": datetime.now(UTC) + timedelta(hours=1),
        **claims,
    }
    return jwt.encode(body, PRIVATE_KEY, algorithm="ES256")


def as_handler(email: str = DANA) -> dict[str, str]:
    """The headers of a request from a signed-in handler."""
    return {"Authorization": f"Bearer {token(email)}"}


def as_agent() -> dict[str, str]:
    """The headers of a request from the agent's side."""
    return {"X-API-Key": API_KEY}


def as_both(email: str = DANA) -> dict[str, str]:
    """The headers of a test that plays the agent and a signed-in handler at once."""
    return {**as_agent(), **as_handler(email)}
