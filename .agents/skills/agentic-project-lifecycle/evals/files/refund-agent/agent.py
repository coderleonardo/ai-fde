"""Refund agent for an online shop: reads a customer email and issues a refund."""

import os

from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

SYSTEM_PROMPT = """You handle refund requests for our shop.
Read the customer's email. If the refund is fair, issue it with the refund tool.
Never refund more than $200 without a manager. Work out the refund amount yourself."""


@tool
def issue_refund(order_id: str, amount: float) -> str:
    """Send a refund to the customer's card."""
    payments.refund(order_id, amount)  # calls the payment provider
    return f"Refunded {amount} on {order_id}"


@tool
def send_email(to: str, body: str) -> str:
    """Email the customer."""
    mailer.send(to, body)
    return "sent"


agent = create_agent(
    model=ChatOpenAI(model="gpt-4o-mini", api_key=os.environ["OPENAI_API_KEY"]),
    tools=[issue_refund, send_email],
    system_prompt=SYSTEM_PROMPT,
)


def handle(email_text: str) -> None:
    agent.invoke({"messages": [{"role": "user", "content": email_text}]})
