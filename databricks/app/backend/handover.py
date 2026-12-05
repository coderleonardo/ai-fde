"""The sign-in the app hands the Copilot for one turn, and checks when the Copilot calls
back with it.

On Databricks, the proxy in front of each app says who sent a request, so a call from
the Copilot's app arrives as the Copilot, never as the handler. The app signs a short
token naming the handler with a secret only it and nothing else holds, and the Copilot
carries it in X-UnderCover-Sign-In, so every call it makes acts as that handler.
"""

import os
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import HTTPException

AUDIENCE = "undercover-copilot"
ALGORITHM = "HS256"
LASTS = timedelta(minutes=30)  # a turn is stopped after 20


def secret() -> str:
    """The key the app signs hand-overs with, from UNDERCOVER_SIGN_IN_SECRET."""
    key = os.getenv("UNDERCOVER_SIGN_IN_SECRET")
    if not key:
        raise HTTPException(503, "UNDERCOVER_SIGN_IN_SECRET isn't set")
    return key


def mint(email: str) -> str:
    """A hand-over for a handler, good for 30 minutes."""
    claims = {"email": email, "aud": AUDIENCE, "exp": datetime.now(UTC) + LASTS}
    return jwt.encode(claims, secret(), algorithm=ALGORITHM)


def email_of(token: str) -> str:
    """The handler a valid hand-over names, or raise a 401."""
    try:
        claims = jwt.decode(token, secret(), algorithms=[ALGORITHM], audience=AUDIENCE)
    except jwt.PyJWTError as invalid:
        raise HTTPException(401, "The Copilot's sign-in isn't valid") from invalid
    return claims["email"]
