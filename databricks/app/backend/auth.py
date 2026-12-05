"""Who is signed in: Databricks says so in front of the app.

Every request to a Databricks App passes its proxy, which signs the visitor in to the
workspace and names them in X-Forwarded-Email; the app finds the handler by that
email. A call from the Copilot carries the handler's hand-over (backend/handover.py)
in X-UnderCover-Sign-In instead, since the proxy names the Copilot's app as its sender.
The agent's side sends UNDERCOVER_API_KEY in X-API-Key.
"""

import json
import os
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import APIKeyHeader
from sqlalchemy import select

from backend import handover
from backend.db import Db
from backend.models import Handler
from backend.tables import handlers

router = APIRouter()
api_key = APIKeyHeader(name="X-API-Key", auto_error=False)
handed_over = APIKeyHeader(name="X-UnderCover-Sign-In", auto_error=False)


def forwarded_email(request: Request) -> str | None:
    """Who Databricks' proxy signed in. A request naming more than one is refused:
    anything but the proxy's own is a caller's forgery."""
    sent = request.headers.getlist("X-Forwarded-Email")
    if len(sent) > 1:
        raise HTTPException(401, "More than one X-Forwarded-Email")
    return sent[0] if sent else None


def email_of(email: str | None, sign_in: str | None) -> str:
    """Whose request it is: the hand-over's handler, or whoever Databricks signed in."""
    if sign_in is not None:
        return handover.email_of(sign_in)
    if email is None:
        raise HTTPException(401, "Sign in first")
    return email


def signed_in(
    email: Annotated[str | None, Depends(forwarded_email)],
    sign_in: Annotated[str | None, Depends(handed_over)],
    db: Db,
) -> Handler:
    """The handler who is signed in, or raise a 401."""
    who = email_of(email, sign_in)
    data = db.scalar(select(handlers.c.data).where(handlers.c.email == who))
    if data is None:
        raise HTTPException(401, f"{who} isn't one of our handlers")
    return Handler(**json.loads(data))


SignedIn = Annotated[Handler, Depends(signed_in)]


def agent_key() -> str | None:
    """The agent's key, from UNDERCOVER_API_KEY. Without it, nothing is the agent."""
    return os.getenv("UNDERCOVER_API_KEY") or None


def from_agent(key: str | None) -> bool:
    """Whether a request carries the agent's key."""
    expected = agent_key()
    if expected is None or key is None:
        return False
    return secrets.compare_digest(key.encode(), expected.encode())


def the_agent(key: Annotated[str | None, Depends(api_key)]) -> None:
    """Let the agent's side through, or raise a 401."""
    if not from_agent(key):
        raise HTTPException(401, "This needs the agent's API key")


def agent_or_handler(
    key: Annotated[str | None, Depends(api_key)],
    email: Annotated[str | None, Depends(forwarded_email)],
    sign_in: Annotated[str | None, Depends(handed_over)],
    db: Db,
) -> None:
    """Let the agent or a signed-in handler through, or raise a 401."""
    if not from_agent(key):
        signed_in(email, sign_in, db)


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
AGENT = Depends(the_agent)
AGENT_OR_HANDLER = Depends(agent_or_handler)


@router.get("/api/me", operation_id="get_signed_in_handler")
def get_signed_in_handler(handler: SignedIn) -> Handler:
    """Read the handler who is signed in."""
    return handler
