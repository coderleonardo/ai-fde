"""The claim agent's memory of each customer, in LangGraph's Postgres store in Lakebase,
beside the checkpoints in this app's schema.

Each customer's memories are used only for that customer's claims (claims manual
section 11), and the story and the documents never go in: a story is where a
customer's text could try to instruct us, and the documents hold medical records.
With no embeddings index, a search finds the customer's newest memories.
"""

import json
from functools import cache

from langgraph.store.base import BaseStore
from langgraph.store.postgres import PostgresStore
from psycopg import Error as PostgresError
from psycopg_pool import PoolTimeout

from agent import checkpoints
from agent.refusals import ToolRefused

# Lakebase can't be reached, or refused the call
UNREACHABLE = (PostgresError, PoolTimeout)
SEARCH_LIMIT = 5


@cache
def lakebase_store(pool: checkpoints.Pool) -> PostgresStore:
    """The store on the app's pool, with its tables set up once."""
    memories = PostgresStore(pool)  # pyright: ignore[reportArgumentType]  a pool is a Conn
    memories.setup()
    return memories


def store() -> BaseStore | None:
    """This app's memory, in Lakebase when LAKEBASE_ENDPOINT is set, or none."""
    pool = checkpoints.pool()
    return lakebase_store(pool) if pool else None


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
    """Save a decided claim and its decision under its customer, keyed by the claim,
    and return what was saved."""
    events = [claim_event(claim), decision_event(claim)]
    memory.put(
        ("customers", claim["customer_id"]),
        claim["claim_id"],
        {"content": "\n".join(events)},
    )
    return events


def search(memory: BaseStore, customer_id: str, claim_id: str, query: str) -> list[str]:
    """What we remember about one customer, newest first, leaving out the claim being
    worked, which a claim worked again would otherwise find. When Lakebase can't be
    reached, the model gets that as a refusal."""
    del query  # no embeddings index: the newest memories, not the closest
    try:
        found = memory.search(("customers", customer_id), limit=SEARCH_LIMIT + 1)
    except UNREACHABLE as error:
        raise ToolRefused(f"Memory can't be reached: {error}") from error
    return [item.value["content"] for item in found if item.key != claim_id][
        :SEARCH_LIMIT
    ]
