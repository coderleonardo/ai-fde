"""Who is signed in: Supabase Auth's tokens, checked against the project's public keys.

The project signs each sign-in with a private key it keeps, and publishes the public
keys, so the backend checks a token with no secret of its own.
"""

import json
import os
from functools import cache
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from backend.db import Db
from backend.models import Handler
from backend.tables import handlers

DEFAULT_URL = "http://127.0.0.1:54321"
AUDIENCE = "authenticated"
ALGORITHMS = ["ES256", "RS256"]

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


def supabase_url() -> str:
    """Supabase's address, from VITE_SUPABASE_URL, or the local default."""
    return os.getenv("VITE_SUPABASE_URL", DEFAULT_URL)


@cache
def keys(url: str) -> jwt.PyJWKClient:
    """The project's public keys, fetched once and again for a key not yet seen."""
    return jwt.PyJWKClient(f"{url}/auth/v1/.well-known/jwks.json")


def signing_key(token: str) -> jwt.PyJWK:
    """The public key a token was signed with."""
    return keys(supabase_url()).get_signing_key_from_jwt(token)


def email_of(token: str) -> str:
    """The email address of a valid sign-in, or raise a 401 or a 503."""
    try:
        claims = jwt.decode(
            token, signing_key(token), algorithms=ALGORITHMS, audience=AUDIENCE
        )
    except jwt.PyJWKClientConnectionError as down:
        raise HTTPException(503, "Can't reach Supabase to check the sign-in") from down
    except jwt.PyJWTError as invalid:
        raise HTTPException(401, "The sign-in isn't valid. Sign in again") from invalid
    return claims["email"]


def signed_in(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Db,
) -> Handler:
    """The handler who is signed in, or raise a 401."""
    if credentials is None:
        raise HTTPException(401, "Sign in first")
    email = email_of(credentials.credentials)
    data = db.scalar(select(handlers.c.data).where(handlers.c.email == email))
    if data is None:
        raise HTTPException(401, f"{email} isn't one of our handlers")
    return Handler(**json.loads(data))


SignedIn = Annotated[Handler, Depends(signed_in)]


def senior(handler: SignedIn) -> Handler:
    """The signed-in handler, if they can sign off payouts over the limit."""
    if not handler.can_approve_over_limit:
        raise HTTPException(
            403,
            f"{handler.name} can't sign off payouts over the limit, "
            "so only a senior handler can do this",
        )
    return handler


Senior = Annotated[Handler, Depends(senior)]
SIGNED_IN = Depends(signed_in)


@router.get("/api/me", operation_id="get_signed_in_handler")
def get_signed_in_handler(handler: SignedIn) -> Handler:
    """Read the handler who is signed in."""
    return handler
