import boto3
import httpx
from agent.gateway import SigV4Auth


def test_a_request_to_the_gateway_is_signed_for_bedrock_agentcore():
    session = boto3.Session(
        aws_access_key_id="AKIDEXAMPLE",
        aws_secret_access_key="not-a-real-secret",  # noqa: S106  made up for the test
        aws_session_token="not-a-real-token",  # noqa: S106  made up for the test
        region_name="us-east-1",
    )
    request = httpx.Request("POST", "https://gateway.example/mcp", json={"id": 1})
    signed = next(SigV4Auth(session).sync_auth_flow(request))
    authorization = signed.headers["Authorization"]
    assert authorization.startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/")
    assert "/us-east-1/bedrock-agentcore/aws4_request" in authorization
    assert signed.headers["X-Amz-Date"]
    assert signed.headers["X-Amz-Security-Token"] == "not-a-real-token"
