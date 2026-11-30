"""The claim agent's tools through the AgentCore Gateway, signed with AWS SigV4."""

import json
from collections.abc import Generator
from typing import Any

import boto3
import httpx
from botocore.auth import SigV4Auth as BotocoreSigV4Auth
from botocore.awsrequest import AWSRequest
from mcp.shared.exceptions import McpError

from agent import mcp_calls
from agent.catalog import SYSTEMS
from agent.refusals import GatewayRefused

APP = "undercover-app"
CONTEXT = "undercover-context"
SERVICE = "bedrock-agentcore"
# The Gateway's target for each system behind it; the memory isn't behind it.
TARGETS = {"app": APP, "context": CONTEXT}
SIGNED_HEADERS = ("Authorization", "X-Amz-Date", "X-Amz-Security-Token")


class SigV4Auth(httpx.Auth):
    """Sign each request with AWS Signature Version 4, as boto3 does for its own calls,
    with the AWS CLI's credentials and region."""

    requires_request_body = True

    def __init__(self, session: boto3.Session) -> None:
        self.session = session

    def auth_flow(
        self, request: httpx.Request
    ) -> Generator[httpx.Request, httpx.Response]:
        headers = {
            "Host": request.url.netloc.decode(),
            "Content-Type": request.headers.get("content-type", ""),
        }
        aws_request = AWSRequest(
            method=request.method,
            url=str(request.url),
            data=request.content,
            headers=headers,
        )
        credentials = self.session.get_credentials().get_frozen_credentials()
        signer = BotocoreSigV4Auth(credentials, SERVICE, self.session.region_name)
        signer.add_auth(aws_request)
        for name in SIGNED_HEADERS:
            if name in aws_request.headers:
                request.headers[name] = aws_request.headers[name]
        yield request


class GatewayRoute:
    """The app's operations and the context layer's tools as the Gateway's MCP tools,
    named <target>___<operation>."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.auth = SigV4Auth(boto3.Session())

    def call(self, target: str, operation: str, arguments: dict[str, Any]) -> dict:
        """Call one of the Gateway's tools and return its JSON answer."""
        try:
            text = mcp_calls.call(
                self.url, f"{target}___{operation}", arguments, self.auth
            )
        except McpError as error:
            raise GatewayRefused(str(error)) from error
        return json.loads(text)

    def get_claim(self, claim_id: str) -> dict:
        return self.call(APP, "get_claim", {"claim_id": claim_id})

    def get_policy(self, policy_id: str) -> dict:
        return self.call(APP, "get_policy", {"policy_id": policy_id})

    def get_customer(self, customer_id: str) -> dict:
        return self.call(APP, "get_customer", {"customer_id": customer_id})

    def calculate_payout(self, claim_id: str, body: dict) -> dict:
        return self.call(APP, "calculate_payout", {"claim_id": claim_id, **body})

    def record_decision(self, claim_id: str, body: dict) -> dict:
        return self.call(APP, "record_decision", {"claim_id": claim_id, **body})

    def pay_claim(self, claim_id: str, amount: float) -> dict:
        return self.call(APP, "pay_claim", {"claim_id": claim_id, "amount": amount})

    def look_up(self, operation: str, arguments: dict[str, Any]) -> dict:
        return self.call(CONTEXT, operation, arguments)

    def tool_name(self, tool: str) -> str:
        """The name the Gateway gives one of the agent's tools."""
        target = TARGETS.get(SYSTEMS[tool])
        return f"{target}___{tool}" if target else tool
