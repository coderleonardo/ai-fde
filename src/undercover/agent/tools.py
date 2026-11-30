"""The claim agent's tools, and the context they read their claim from.

Each tool is a thin layer over the route's operation, filling in what the agent
already knows: the claim, its policy and its customer. The model can then act only on
its own claim and read only its own customer's data (claims manual section 11).
"""

from dataclasses import dataclass
from typing import Literal

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from agent import api, claims
from agent.routes import Route

Document = Literal["wording", "manual"]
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
    run it's in, if any, and the route its tools take."""

    claim_id: str
    run_id: str | None
    policy_id: str
    customer_id: str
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


@tool
def list_sections(document: Document) -> str:
    """List the numbered sections of the policy wording or the claims manual."""
    return "\n".join(section["title"] for section in api.list_sections(document))


@tool
def read_section(
    document: Document, number: int, runtime: ToolRuntime[ClaimContext]
) -> str:
    """Read one numbered section of the policy wording or the claims manual."""
    return api.read_section(runtime.context.claim_id, document, number)["text"]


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
    }
    context = runtime.context
    return context.route.record_decision(context.claim_id, body)


CLAIM_TOOLS = [
    get_claim,
    get_policy,
    get_customer,
    list_sections,
    read_section,
    calculate_payout,
    record_decision,
]
