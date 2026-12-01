"""The claim agent's memory of each customer, in AgentCore Memory.

The agent reads and writes it directly, outside the Gateway, limited by its AWS
credentials. Each customer's memories are used only for that customer's claims
(claims manual section 11), and the story and the documents never go in: a story is
where a customer's text could try to instruct us, and the documents hold medical
records.
"""

import json
import logging
import os

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.store.base import BaseStore
from langgraph_checkpoint_aws import AgentCoreMemoryStore

from agent.refusals import ToolRefused

# AgentCore can't be reached, or refused the call
UNREACHABLE = (BotoCoreError, ClientError)
SEARCH_LIMIT = 5
log = logging.getLogger(__name__)


def store(setting: str = "UNDERCOVER_MEMORY_ID") -> BaseStore | None:
    """The memory whose id is in a setting, the claim agent's by default, in the AWS
    CLI's region, or none."""
    memory_id = os.getenv(setting)
    if not memory_id:
        return None
    region = boto3.Session().region_name
    return AgentCoreMemoryStore(memory_id=memory_id, region_name=region)


def claim_event(claim: dict) -> str:
    """The claim as the customer's message: what was claimed, when and where."""
    items = [
        {"description": i["description"], "amount": i["amount"]} for i in claim["items"]
    ]
    return (
        f"Claim {claim['claim_id']}: {claim['summary']}. Benefit claimed: "
        f"{claim['claim_type']}. Incident on {claim['incident_date']} in "
        f"{claim['incident_location']}. Items: {json.dumps(items)}"
    )


def decision_event(claim: dict) -> str:
    """The decision as the agent's message."""
    return (
        f"Decision on {claim['claim_id']}: {claim['decision']}, payout "
        f"${claim['payout']:,.2f}, under {claim['policy_section']}. {claim['reasons']}"
    )


def save(memory: BaseStore, claim: dict) -> list[str]:
    """Save a decided claim and its decision as two events, with the customer as the
    actor and the claim as the session, and return what was saved."""
    namespace = (claim["customer_id"], claim["claim_id"])
    events = [claim_event(claim), decision_event(claim)]
    memory.put(namespace, "claim", {"message": HumanMessage(events[0])})
    memory.put(namespace, "decision", {"message": AIMessage(events[1])})
    return events


def search(memory: BaseStore, customer_id: str, claim_id: str, query: str) -> list[str]:
    """What we remember about one customer, leaving out the summary of the claim being
    worked, which a claim worked again would otherwise find. When AgentCore can't be
    reached, the model gets that as a refusal."""
    try:
        found = memory.search(
            ("customers", customer_id), query=query, limit=SEARCH_LIMIT
        )
    except UNREACHABLE as error:
        raise ToolRefused(f"Memory can't be reached: {error}") from error
    this_claim = f"/claims/{claim_id}/"
    return [
        item.value["content"]
        for item in found
        if not any(this_claim in n for n in item.value.get("namespaces", []))
    ]
