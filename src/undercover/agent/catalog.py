"""Which system answers each of the claim agent's tools."""

from typing import Literal

System = Literal["app", "context", "memory"]

SYSTEMS: dict[str, System] = {
    **dict.fromkeys(
        (
            "get_claim",
            "get_policy",
            "get_customer",
            "calculate_payout",
            "record_decision",
        ),
        "app",
    ),
    **dict.fromkeys(
        (
            "lookup_term",
            "describe_fields",
            "get_plan",
            "get_claim_rules",
            "search_reference_data",
            "search_documents",
            "read_section",
        ),
        "context",
    ),
    "list_sections": "context",
    "search_memory": "memory",
}
