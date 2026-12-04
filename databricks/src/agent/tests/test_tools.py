from langchain.agents import create_agent

from agent import tools
from agent.tests.stubs import context, stub


def schema(tool) -> set[str]:
    return set(tool.tool_call_schema.model_json_schema()["properties"])


def test_the_worker_tools():
    assert [t.name for t in tools.CLAIM_TOOLS] == [
        "get_claim",
        "get_policy",
        "get_customer",
        "lookup_term",
        "describe_fields",
        "get_plan",
        "get_claim_rules",
        "search_reference_data",
        "search_documents",
        "read_section",
        "calculate_payout",
        "record_decision",
    ]


def test_the_model_never_sets_the_claim_or_the_run():
    for tool in tools.CLAIM_TOOLS:
        hidden = {"claim_id", "policy_id", "customer_id", "run_id", "decided_by"}
        assert not schema(tool) & (hidden | {"runtime"}), tool.name


def test_a_worker_reads_the_claim_in_its_context():
    worker = create_agent(
        stub(("get_claim", {})),
        tools=tools.CLAIM_TOOLS,
        context_schema=tools.ClaimContext,
    )
    messages = worker.invoke(
        {"messages": [{"role": "user", "content": "Go."}]},
        context=context("CLM-1002"),
    )["messages"]
    assert '"claim_id": "CLM-1002"' in messages[2].text
    assert '"status"' not in messages[2].text, "only what the customer wrote"
