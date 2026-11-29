"""The claim agent's own API: an OpenAPI document of only its operations.

The AgentCore Gateway makes a tool of every operation in the document it's given, so
the dashboard's routes, the evaluations and the sign-off stay out of the agent's
reach. The deployment adds the app's address as its server.
"""

from fastapi import APIRouter, Request
from fastapi.openapi.utils import get_openapi
from fastapi.routing import APIRoute, iter_route_contexts

from backend.auth import AGENT_OR_HANDLER

OPERATIONS = {
    "get_claim",
    "get_policy",
    "get_customer",
    "list_sections",
    "read_section",
    "calculate_payout",
    "record_decision",
    "pay_claim",
}

router = APIRouter()


@router.get(
    "/api/agent/openapi.json",
    operation_id="get_agent_api",
    dependencies=[AGENT_OR_HANDLER],
)
def get_agent_api(request: Request) -> dict:
    """Read the OpenAPI document of the claim agent's operations, with no servers."""
    routes = [
        context
        for context in iter_route_contexts(request.app.routes)
        if isinstance(context.original_route, APIRoute)
        and context.original_route.operation_id in OPERATIONS
    ]
    return get_openapi(title="UnderCover claim agent", version="1", routes=routes)
