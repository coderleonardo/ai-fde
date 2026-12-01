"""The Copilot's tools, and the context they read the handler's sign-in from.

Each tool is a thin layer over the app, with the handler's own sign-in, or over the
context layer's route. The sign-in lives in the graph's context only, never in its
state or its config, so it's never saved.
"""

import json
from dataclasses import dataclass, field
from typing import Literal

from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from agent import tools as claim_tools
from agent.copilot import app_api, success, waiting
from agent.refusals import Refusal
from agent.routes import Route

EvalSet = Literal["evaluation", "held_out"]


class CopilotRefused(Refusal):
    """The Copilot won't do what was asked, for the reason given."""


@dataclass(frozen=True)
class CopilotContext:
    """A turn's context: the sign-in of the handler it works for, who they are as
    the app says, the conversation and turn, and the context layer's route."""

    sign_in: str = field(repr=False)
    handler: dict
    conversation_id: str
    turn_id: str
    route: Route


Runtime = ToolRuntime[CopilotContext]


def sign_in(runtime: Runtime) -> str:
    return runtime.context.sign_in


# Claims


@tool
def list_claims(runtime: Runtime) -> list[dict]:
    """List the claims queue: each claim with its customer, status and decision."""
    return app_api.list_claims(sign_in(runtime))


@tool
def get_claim(claim_id: str, runtime: Runtime) -> dict:
    """Read a claim in full, with its decision, payout and calculation, its payment,
    and each decision a handler sent back with its note."""
    return app_api.get_claim(sign_in(runtime), claim_id)


@tool
def get_claim_steps(claim_id: str, runtime: Runtime) -> list[dict]:
    """Read the claim agent's steps on a claim, in order."""
    return app_api.list_steps(sign_in(runtime), claim_id)


# Customers and policies


@tool
def get_policy(policy_id: str, runtime: Runtime) -> dict:
    """Read a policy: its plan and limits, add-ons, trip and travelers."""
    return app_api.get_policy(sign_in(runtime), policy_id)


@tool
def find_customer(name_or_id: str, runtime: Runtime) -> list[dict]:
    """Find a customer by name, or read one by id (CUS-...), with their policies,
    their earlier claims and their claims in the queue."""
    handler = sign_in(runtime)
    if name_or_id.upper().startswith("CUS-"):
        customer = app_api.get_customer(handler, name_or_id.upper())
        found = [{"customer": customer, "policy_ids": None}]
    else:
        found = app_api.find_customers(handler, name_or_id)
    queue = app_api.list_claims(handler)
    return [
        {
            **match,
            "claims_in_queue": [
                claim
                for claim in queue
                if claim["customer_id"] == match["customer"]["customer_id"]
            ],
        }
        for match in found
    ]


# The agent's work


@tool
def get_latest_dispatch(runtime: Runtime) -> dict:
    """Read the latest dispatch: its claims, where each stands, and its summary."""
    return app_api.get_latest_dispatch(sign_in(runtime))


@tool
def list_evaluations(runtime: Runtime) -> list[dict]:
    """List the evaluations, newest first, with their measures."""
    return app_api.list_evaluations(sign_in(runtime))


@tool
def get_settings(runtime: Runtime) -> dict:
    """Read the approval limit and the business objectives."""
    settings = app_api.get_settings(sign_in(runtime))
    return {k: settings[k] for k in ("approval_limit", "objectives")}


@tool
def start_dispatch(runtime: Runtime, agents: int | None = None) -> str:
    """Start a dispatch of the queue with this many claim agents at once, or the
    number in the settings when the handler doesn't say."""
    handler = sign_in(runtime)
    run = app_api.start_dispatch(handler, waiting.agents_or_settings(handler, agents))
    return f"Started dispatch {run['run_id']} with {run['concurrency']} claim agents."


@tool
def start_evaluation(
    eval_set: EvalSet, tiny: bool, runtime: Runtime, agents: int | None = None
) -> str:
    """Start an evaluation of a labeled set, whole or only its five tiny claims, with
    this many claim agents at once, or the number in the settings."""
    handler = sign_in(runtime)
    count = waiting.agents_or_settings(handler, agents)
    run = app_api.start_evaluation(handler, count, eval_set, tiny)
    return f"Started evaluation {run['run_id']} with {count} claim agents."


@tool
def wait_for_run(run_id: str, runtime: Runtime) -> dict:
    """Wait for a dispatch or an evaluation the Copilot started to end, up to 15
    minutes, and report how it ended or that it's still going."""
    run = waiting.wait_for(sign_in(runtime), run_id)
    if run["status"] == "running":
        page = "the queue" if run["kind"] == "dispatch" else "the Scoreboard"
        return {
            "status": "still running after 15 minutes",
            "follow_it_on": page,
            "run_id": run_id,
        }
    return {k: run[k] for k in ("run_id", "kind", "status", "summary", "totals")}


@tool
def what_needs_a_handler(runtime: Runtime) -> dict:
    """List what in the queue needs a handler: payouts held for sign-off, claims
    referred or left for a handler, and claims sent back the agent hasn't worked."""
    queue = app_api.list_claims(sign_in(runtime))
    return {
        "held_for_sign_off": [c for c in queue if c["status"] == "awaiting_signoff"],
        "referred": [
            c for c in queue if c["status"] == "decided" and c["decision"] == "refer"
        ],
        "sent_back_not_worked": [c for c in queue if c["status"] == "sent_back"],
    }


@tool
def check_success_criteria(runtime: Runtime) -> dict:
    """Check the three success criteria agreed for the pilot: start an evaluation of
    the whole held-out set, wait for it, and work out each figure from the records."""
    return success.check(sign_in(runtime))


# Actions


@tool
def send_back_claim(claim_id: str, note: str, runtime: Runtime) -> str:
    """Send a payout held for sign-off back to the claim agent with a note saying
    what to look at again, up to 1,000 characters."""
    claim = app_api.send_back(sign_in(runtime), claim_id, note)
    return f"Sent {claim_id} back; it is now {claim['status']}."


@tool
def sign_off_claim(claim_id: str, runtime: Runtime) -> Command:
    """Sign off a payout held for sign-off, which pays it. The handler confirms on a
    card first; nothing is paid until they do."""
    context = runtime.context
    if not context.handler["can_approve_over_limit"]:
        raise CopilotRefused(
            f"{context.handler['name']} can't sign off payouts over the approval "
            "limit; a senior handler, such as Dana Whitfield, can."
        )
    claim = app_api.get_claim(context.sign_in, claim_id)
    if claim["status"] != "awaiting_signoff" or claim["evaluation_id"]:
        raise CopilotRefused(f"{claim_id} isn't waiting for a sign-off")
    customer = app_api.get_customer(context.sign_in, claim["customer_id"])
    card = {
        "claim_id": claim_id,
        "customer": customer["name"],
        "amount": claim["payout"],
        "reason": claim["reasons"],
    }
    asked = ToolMessage(
        f"Asked {context.handler['name']} to confirm signing off {claim_id}.",
        tool_call_id=runtime.tool_call_id or "",
        name="sign_off_claim",
    )
    return Command(update={"confirmation": card, "messages": [asked]})


CONTEXT_TOOLS = [
    claim_tools.lookup_term,
    claim_tools.describe_fields,
    claim_tools.get_plan,
    claim_tools.get_claim_rules,
    claim_tools.search_reference_data,
    claim_tools.search_documents,
    claim_tools.read_section,
]

COPILOT_TOOLS = [
    list_claims,
    get_claim,
    get_claim_steps,
    get_policy,
    find_customer,
    get_latest_dispatch,
    list_evaluations,
    get_settings,
    *CONTEXT_TOOLS,
    start_dispatch,
    start_evaluation,
    wait_for_run,
    what_needs_a_handler,
    check_success_criteria,
    send_back_claim,
    sign_off_claim,
]

KINDS = {
    **dict.fromkeys(("list_claims", "get_claim", "get_claim_steps"), "claims"),
    **dict.fromkeys(("get_policy", "find_customer"), "customers"),
    **dict.fromkeys((t.name for t in CONTEXT_TOOLS), "context"),
    **dict.fromkeys(
        (
            "get_latest_dispatch",
            "list_evaluations",
            "get_settings",
            "wait_for_run",
            "what_needs_a_handler",
        ),
        "work",
    ),
    **dict.fromkeys(
        (
            "start_dispatch",
            "start_evaluation",
            "check_success_criteria",
            "send_back_claim",
            "sign_off_claim",
        ),
        "action",
    ),
}


def main_input(arguments: dict) -> str:
    """A tool call's main input, as its card shows it: its first argument."""
    return str(next(iter(arguments.values()), ""))


def shown(value: object) -> str:
    return value if isinstance(value, str) else json.dumps(value)
