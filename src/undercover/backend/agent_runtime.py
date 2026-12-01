"""The two ways the app reaches the UnderCover Agent's AgentCore app: posting to it on
the laptop, or invoking it on AgentCore Runtime. Each turns what happened into the
agent's answer or one of three exceptions."""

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


class AgentNotTaken(Exception):
    """The agent didn't take the work: the request never got there, or got an error
    answer."""


class AgentMayHaveIt(Exception):
    """Something went wrong once the request was sent, so the agent may have taken
    the work."""


def base_url() -> str:
    """The agent's address on the laptop, from UNDERCOVER_AGENT, or its default."""
    return os.getenv("UNDERCOVER_AGENT", DEFAULT_URL)


def runtime_arn() -> str | None:
    """The agent's runtime on AgentCore Runtime, from UNDERCOVER_AGENT_RUNTIME."""
    return os.getenv("UNDERCOVER_AGENT_RUNTIME") or None


def post_local(payload: dict) -> dict:
    """Post a payload to the agent at its address, with the agent's key."""
    key = os.getenv("UNDERCOVER_API_KEY", "")
    try:
        response = httpx.post(
            f"{base_url()}/invocations",
            json=payload,
            headers={"Authorization": f"Bearer {key}"},
            timeout=TIMEOUT,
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


def invoke_runtime(arn: str, payload: dict) -> dict:
    """Invoke the agent's runtime with a payload, in a new session, in the region the
    app runs in."""
    client = boto3.client("bedrock-agentcore", config=RUNTIME_CONFIG)
    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=arn,
            runtimeSessionId=session_id(),
            payload=json.dumps(payload),
        )
    except (NeverConnected, ClientError) as error:
        raise AgentNotTaken(str(error)) from error
    except BotoCoreError as error:
        raise AgentMayHaveIt(str(error)) from error
    try:
        return json.loads(response["response"].read())
    except BotoCoreError as error:
        raise AgentMayHaveIt(str(error)) from error


def invoke(payload: dict) -> dict:
    """Send a payload to the agent, on Runtime when its runtime is set."""
    arn = runtime_arn()
    return invoke_runtime(arn, payload) if arn else post_local(payload)
