"""How the app reaches an Agent Bricks app, the UnderCover Agent's or the Copilot's:
posting an operation to its /api/invocations, as one invocation with an id of its own,
through Databricks' proxy. Each call turns what happened into the app's answer or one
of three exceptions."""

import os
from uuid import uuid4

import httpx

from on_databricks import app_auth

AGENT_APP = "agent-bricks-uc-agent"
DEFAULT_URL = "http://127.0.0.1:8080"  # agentbricks dev --app-port 8080
# One attempt, since a retried call could start the same work twice; the agent
# answers at once and works on in the background.
TIMEOUT = httpx.Timeout(20.0, connect=5.0)


class AgentRefused(Exception):
    """The app refused the work, with its reason."""


class AgentNotTaken(Exception):
    """The agent didn't take the work: the request never got there, or got an error
    answer."""


class AgentMayHaveIt(Exception):
    """Something went wrong once the request was sent, so the agent may have taken
    the work."""


def base_url() -> str:
    """The agent's address: UNDERCOVER_AGENT, its app's on Databricks, or the local
    default."""
    return app_auth.address("UNDERCOVER_AGENT", AGENT_APP, DEFAULT_URL)


def post(url: str, payload: dict, session_id: str, headers: dict[str, str]) -> dict:
    """Post an operation to an Agent Bricks app as one invocation in a session, and
    return what its handler answered."""
    invocation = {"id": str(uuid4()), "session_id": session_id, "input": payload}
    try:
        response = httpx.post(
            f"{url}/api/invocations",
            json=invocation,
            headers={**app_auth.headers(), **headers},
            timeout=TIMEOUT,
        )
    except (httpx.ConnectError, httpx.ConnectTimeout) as error:
        raise AgentNotTaken(str(error)) from error
    except httpx.TransportError as error:
        raise AgentMayHaveIt(str(error)) from error
    if response.is_error:
        raise AgentNotTaken(f"{response.status_code}: {response.text}")
    answer = response.json()
    if answer.get("status") != "completed":
        raise AgentNotTaken(f"{answer.get('status')}: {answer.get('error')}")
    return answer["output"]


def invoke(payload: dict) -> dict:
    """Send a payload to the agent with its key, in a session of its own."""
    key = os.getenv("UNDERCOVER_API_KEY", "")
    return post(base_url(), payload, str(uuid4()), {"X-API-Key": key})
