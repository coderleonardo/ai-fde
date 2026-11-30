"""The model on Groq, with its key from AgentCore Identity."""

import os

from bedrock_agentcore.identity.auth import requires_api_key
from langchain_openai import ChatOpenAI

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
MODEL = "qwen/qwen3.8-27b"


def secret(name: str) -> str:
    """One of the project's credentials, from AgentCore Identity when deployed, or from
    .env.local under agentcore dev."""
    if os.getenv("LOCAL_DEV") == "1":
        return os.environ[f"AGENTCORE_CREDENTIAL_{name.upper()}"]

    @requires_api_key(provider_name=os.environ[f"AGENTCORE_CREDENTIAL_{name.upper()}_NAME"])
    def fetch(api_key: str) -> str:
        return api_key

    return fetch()


def load_model() -> ChatOpenAI:
    """The model on Groq, through its OpenAI-compatible endpoint."""
    return ChatOpenAI(
        model=MODEL,
        base_url=GROQ_BASE_URL,
        api_key=secret("Groq"),
        max_tokens=800,  # Groq's free tier allows 1,000 output tokens a minute
        timeout=120,
        max_retries=5,
    )
