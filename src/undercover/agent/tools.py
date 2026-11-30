"""The claim agent's tools, and the context they read their claim from.

Each tool is a thin layer over the route's operation, filling in what the agent
already knows: the claim, its policy and its customer. The model can then act only on
its own claim and read only its own customer's data (claims manual section 11).
"""

import json
from dataclasses import dataclass
from typing import Literal, cast

from langchain.tools import ToolRuntime, tool
from langgraph.store.base import BaseStore
from pydantic import BaseModel, Field

from agent import claims, memory
from agent.refusals import ToolRefused
from agent.routes import Route

Document = Literal["wording", "manual"]
Record = Literal["claim", "policy", "previous_claim"]
Plan = Literal["economy", "premium", "first"]
Benefit = Literal[
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]


@dataclass(frozen=True)
class ClaimContext:
    """A claim worker's context: the one claim it works, its policy and customer, the
    run it's in, if any, who its decisions are recorded as, and the route its tools
    take."""

    claim_id: str
    run_id: str | None
    policy_id: str
    customer_id: str
    decided_by: str
    route: Route


@tool
def get_claim(runtime: ToolRuntime[ClaimContext]) -> str:
    """Read the claim: the story, the items claimed and the documents."""
    context = runtime.context
    return claims.claim_text(context.route.get_claim(context.claim_id))


@tool
def get_policy(runtime: ToolRuntime[ClaimContext]) -> dict:
    """Read the claim's policy: the plan and limits, the add-ons, the trip and
    travelers."""
    context = runtime.context
    return context.route.get_policy(context.policy_id)


@tool
def get_customer(runtime: ToolRuntime[ClaimContext]) -> dict:
    """Read the claim's customer and their claim history."""
    context = runtime.context
    return context.route.get_customer(context.customer_id)


def answered(answer: dict) -> tuple[str, dict]:
    """A context layer's answer for the model, and kept whole for its step."""
    return json.dumps(answer), answer


@tool(response_format="content_and_artifact")
def lookup_term(term: str, runtime: ToolRuntime[ClaimContext]) -> tuple[str, dict]:
    """Look up a term the policy wording defines, with the sections it comes from."""
    return answered(runtime.context.route.look_up("lookup_term", {"term": term}))


@tool(response_format="content_and_artifact")
def describe_fields(
    record: Record, runtime: ToolRuntime[ClaimContext]
) -> tuple[str, dict]:
    """Describe the fields of a claim, a policy or a previous claim."""
    return answered(
        runtime.context.route.look_up("describe_fields", {"record": record})
    )


@tool(response_format="content_and_artifact")
def get_plan(plan: Plan, runtime: ToolRuntime[ClaimContext]) -> tuple[str, dict]:
    """Read a plan's limits, waiting periods and deductible, and the add-ons."""
    return answered(runtime.context.route.look_up("get_plan", {"plan": plan}))


@tool(response_format="content_and_artifact")
def get_claim_rules(runtime: ToolRuntime[ClaimContext]) -> tuple[str, dict]:
    """Read the rules claims operations applies to every claim."""
    return answered(runtime.context.route.look_up("get_claim_rules", {}))


@tool(response_format="content_and_artifact")
def search_reference_data(
    query: str, runtime: ToolRuntime[ClaimContext]
) -> tuple[str, dict]:
    """Find the outside facts, such as storms, strikes and prices, with every word."""
    return answered(
        runtime.context.route.look_up("search_reference_data", {"query": query})
    )


@tool(response_format="content_and_artifact")
def search_documents(
    query: str, runtime: ToolRuntime[ClaimContext]
) -> tuple[str, dict]:
    """Find the sections of the wording and the manual that hold every word."""
    return answered(runtime.context.route.look_up("search_documents", {"query": query}))


@tool(response_format="content_and_artifact")
def read_section(
    document: Document, number: int, runtime: ToolRuntime[ClaimContext]
) -> tuple[str, dict]:
    """Read one numbered section of the policy wording or the claims manual."""
    arguments = {"document": document, "number": number}
    return answered(runtime.context.route.look_up("read_section", arguments))


class Line(BaseModel):
    """One covered item or expense on a claim."""

    description: str = Field(description="What the item or expense is")
    amount: float = Field(
        description="The total claimed for the line in US dollars, before any limits. "
        "For several items, the total for all of them"
    )
    quantity: int = Field(
        default=1,
        ge=1,
        description="How many separate items the line holds, such as 3 for three "
        "shirts. A pair or a set is one item",
    )
    kind: Literal[
        "item", "electronics", "cash", "expense", "hotel", "meals_without_receipts"
    ] = Field(
        description=(
            "item: a belonging, or a pair or set that counts as one item. "
            "electronics: only a phone, tablet, laptop, camera or its lens, e-reader "
            "or smartwatch; any other device is an item. "
            "cash: cash that was lost or stolen. "
            "expense: any other cost with a receipt, such as a medical bill, a meal, "
            "a taxi, a fee or a prepaid trip cost. "
            "hotel: a hotel during a trip delay. "
            "meals_without_receipts: meals during a trip delay with no receipts."
        )
    )
    nights: int = Field(default=0, description="For a hotel, the number of nights")
    hours: float = Field(
        default=0, description="For meals without receipts, the delay in hours"
    )


@tool(parse_docstring=True)
def calculate_payout(
    benefit: Benefit,
    lines: list[Line],
    runtime: ToolRuntime[ClaimContext],
    paid_by_others: float = 0.0,
) -> dict:
    """Work out the payout on an approved claim with UnderCover's payout rules.

    Args:
        benefit: The benefit the claim is paid under
        lines: The covered items and expenses, one for each line of the claim, with
            any excluded ones left out. A pair or a set counts as one item
        paid_by_others: Anything a carrier, hotel or other party has paid or
            refunded for the same loss
    """
    body = {
        "benefit": benefit,
        "lines": [line.model_dump() for line in lines],
        "paid_by_others": paid_by_others,
    }
    context = runtime.context
    return context.route.calculate_payout(context.claim_id, body)


@tool
def record_decision(
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reasons: str,
    policy_section: str,
    runtime: ToolRuntime[ClaimContext],
) -> dict:
    """Record the decision on the claim.

    payout is the amount to pay in US dollars, or 0 for a decline or a referral.
    reasons is two or three sentences explaining the decision.
    policy_section is the wording section it rests on, such as "3. Trip Delay".
    """
    body = {
        "decision": decision,
        "payout": payout,
        "reasons": reasons,
        "policy_section": policy_section,
        "decided_by": runtime.context.decided_by,
    }
    context = runtime.context
    return context.route.record_decision(context.claim_id, body)


@tool(response_format="content_and_artifact")
def search_memory(
    query: str, runtime: ToolRuntime[ClaimContext]
) -> tuple[str, list[str]]:
    """Search what we remember about this claim's customer from their earlier claims."""
    context = runtime.context
    store = cast(BaseStore, runtime.store)  # the tool is there only with a store
    try:
        found = memory.search(store, context.customer_id, context.claim_id, query)
    except memory.UNREACHABLE as error:
        raise ToolRefused(f"Memory can't be reached: {error}") from error
    return json.dumps(found), found


CLAIM_TOOLS = [
    get_claim,
    get_policy,
    get_customer,
    lookup_term,
    describe_fields,
    get_plan,
    get_claim_rules,
    search_reference_data,
    search_documents,
    read_section,
    calculate_payout,
    record_decision,
]


def claim_tools(remembering: bool) -> list:
    """The claim agent's tools, with the memory search when memory is on."""
    return [*CLAIM_TOOLS, search_memory] if remembering else CLAIM_TOOLS
