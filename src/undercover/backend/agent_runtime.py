"""The two ways the app reaches an AgentCore app, the UnderCover Agent's or the
Copilot's: posting to it on the laptop, or invoking it on AgentCore Runtime. Each
turns what happened into the app's answer or one of three exceptions."""

import json
import os
from uuid import uuid4

import boto3
import httpx
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from botocore.exceptions import ConnectionError as NeverConnected

DEFAULT_URL = "http://127.0.0.1:8080"
TIMEOUT = 10  # seconds, on the laptop
# One attempt, since a retried call could start the same work twice, inside Lambda's
# 30 seconds with time left for the app's own writes.
RUNTIME_CONFIG = Config(
    retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=20
)


class AgentRefused(Exception):
    """The app refused the work, with its reason."""


class AgentNotTaken(Exception):
    """The agent didn't take the work: the request never got there, or got an error
    answer."""


class RuntimeBusy(AgentNotTaken):
    """Runtime was starting or stopping the session, so the call never got there."""


class AgentMayHaveIt(Exception):
    """Something went wrong once the request was sent, so the agent may have taken
    the work."""


def base_url() -> str:
    """The agent's address on the laptop, from UNDERCOVER_AGENT, or its default."""
    return os.getenv("UNDERCOVER_AGENT", DEFAULT_URL)


def runtime_arn() -> str | None:
    """The agent's runtime on AgentCore Runtime, from UNDERCOVER_AGENT_RUNTIME."""
    return os.getenv("UNDERCOVER_AGENT_RUNTIME") or None


def post(url: str, payload: dict, headers: dict[str, str]) -> dict:
    """Post a payload to an AgentCore app's /invocations at an address."""
    try:
        response = httpx.post(
            f"{url}/invocations", json=payload, headers=headers, timeout=TIMEOUT
        )
    except (httpx.ConnectError, httpx.ConnectTimeout) as error:
        raise AgentNotTaken(str(error)) from error
    except httpx.TransportError as error:
        raise AgentMayHaveIt(str(error)) from error
    if response.is_error:
        raise AgentNotTaken(f"{response.status_code}: {response.text}")
    return response.json()


def session_id() -> str:
    """A new Runtime session's id: Runtime asks for at least 33 characters."""
    return f"{uuid4().hex}{uuid4().hex[:1]}"


def busy(error: ClientError) -> bool:
    """Whether Runtime refused a call because the session is starting or stopping,
    which is safe to try again: the call never reached the app."""
    return error.response.get("Error", {}).get("Code") == "ConflictException"


def invoke_runtime(arn: str, payload: dict, session: str) -> dict:
    """Invoke a runtime with a payload in a session, in the region the app runs in."""
    client = boto3.client("bedrock-agentcore", config=RUNTIME_CONFIG)
    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=arn, runtimeSessionId=session, payload=json.dumps(payload)
        )
    except ClientError as error:
        if busy(error):
            raise RuntimeBusy(str(error)) from error
        raise AgentNotTaken(str(error)) from error
    except NeverConnected as error:
        raise AgentNotTaken(str(error)) from error
    except BotoCoreError as error:
        raise AgentMayHaveIt(str(error)) from error
    try:
        return json.loads(response["response"].read())
    except BotoCoreError as error:
        raise AgentMayHaveIt(str(error)) from error


def invoke(payload: dict) -> dict:
    """Send a payload to the agent, with its key on the laptop, or on Runtime in a
    new session when its runtime is set."""
    arn = runtime_arn()
    if arn:
        return invoke_runtime(arn, payload, session_id())
    key = os.getenv("UNDERCOVER_API_KEY", "")
    return post(base_url(), payload, {"Authorization": f"Bearer {key}"})
