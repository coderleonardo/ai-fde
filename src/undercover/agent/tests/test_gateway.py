import pytest
from agent import claims, harness, mcp_calls, routes, screening
from agent.direct import DirectRoute
from agent.gateway import GatewayRoute
from agent.tests.gateway_stub import StandInGateway
from agent.tests.stubs import approval, decision, stub
from backend.main import app
from backend.tests.signin import as_both, as_handler
from fastapi.testclient import TestClient
from langchain_core.messages import ToolMessage

client = TestClient(app, headers=as_both())
CLAIM = "CLM-1001"
GATEWAY = "https://gateway.example/mcp"


def get(claim_id: str = CLAIM) -> dict:
    return client.get(f"/api/claims/{claim_id}").json()


def steps(claim_id: str = CLAIM) -> list[str]:
    return [s["text"] for s in client.get(f"/api/claims/{claim_id}/steps").json()]


def refused_by(claim_id: str = CLAIM) -> list[str]:
    """Whose each refusal on the claim was."""
    found = client.get(f"/api/claims/{claim_id}/steps").json()
    return [s["detail"]["by"] for s in found if s["kind"] == "refusal"]


@pytest.fixture
def gateway(monkeypatch) -> StandInGateway:
    """Put the agent on the Gateway, with a stand-in answering its tools."""
    stand_in = StandInGateway()
    monkeypatch.setenv("UNDERCOVER_GATEWAY_URL", GATEWAY)
    monkeypatch.setattr(mcp_calls, "call", stand_in.call)
    return stand_in


def model_reads(llm, *calls: str) -> list[str]:
    """The text the model got back for each tool call, in order."""
    return [
        m.text
        for messages in llm.seen
        for m in messages[-1:]
        if isinstance(m, ToolMessage) and m.name in calls
    ]


def test_the_route_is_read_when_a_graph_is_built(monkeypatch):
    assert isinstance(routes.current(), DirectRoute)
    monkeypatch.setenv("UNDERCOVER_GATEWAY_URL", GATEWAY)
    assert isinstance(routes.current(), GatewayRoute)


def test_the_models_tools_go_through_the_gateway(gateway, models):
    llm = stub(
        ("get_claim", {}),
        ("get_policy", {}),
        ("get_customer", {}),
        *approval(CLAIM, 420),
    )
    models(llm)
    assert harness.run_claim(CLAIM, "thread-1") == "CLM-1001: approve, $420.00, paid."
    assert gateway.called == [
        "undercover-app___get_claim",
        "undercover-app___get_policy",
        "undercover-app___get_customer",
        "undercover-app___calculate_payout",
        "undercover-app___record_decision",
        "undercover-app___pay_claim",
    ]
    assert "Called undercover-app___get_policy({})" in steps()


def test_both_routes_give_the_model_the_same_answers(gateway, models, monkeypatch):
    calls = [("get_claim", {}), ("get_policy", {}), ("get_customer", {})]
    on_gateway = stub(*calls)
    models(on_gateway)
    harness.run_claim("CLM-1001", "thread-1")
    monkeypatch.delenv("UNDERCOVER_GATEWAY_URL")
    direct = stub(*calls)
    models(direct)
    harness.run_claim("CLM-1001", "thread-2")
    names = ("get_claim", "get_policy", "get_customer")
    assert model_reads(on_gateway, *names) == model_reads(direct, *names)
    assert len(model_reads(direct, *names)) == len(names)


@pytest.mark.usefixtures("gateway")
def test_the_model_reads_the_same_claim_as_the_check():
    on_gateway = claims.claim_text(GatewayRoute(GATEWAY).get_claim(CLAIM))
    direct = claims.claim_text(DirectRoute("unused").get_claim(CLAIM))
    assert on_gateway == direct
    assert screening.prompt(get())[1].text == f"# Claim\n\n{on_gateway}"


@pytest.mark.parametrize("on_gateway", [True, False])
def test_an_app_refusal_reaches_the_model_on_each_route(
    on_gateway, models, monkeypatch
):
    if on_gateway:
        monkeypatch.setenv("UNDERCOVER_GATEWAY_URL", GATEWAY)
        monkeypatch.setattr(mcp_calls, "call", StandInGateway().call)
    llm = stub(decision("refer", 50), decision("refer", 0))
    models(llm)
    harness.run_claim(CLAIM, "thread-1")
    refusal = llm.seen[1][-1]
    assert isinstance(refusal, ToolMessage)
    assert refusal.status == "error"
    assert "Claims manual section 14: a refer has a payout of 0" in refusal.text
    assert get()["decision"] == "refer"
    assert refused_by() == ["app"]


def test_a_tool_the_gateway_refuses_is_recorded_and_the_work_goes_on(gateway, models):
    gateway.denied.add("undercover-app___get_customer")
    llm = stub(("get_customer", {}), decision("decline", 0))
    models(llm)
    assert harness.run_claim(CLAIM, "thread-1") == "CLM-1001: decline, $0.00."
    refusal = llm.seen[1][-1]
    assert isinstance(refusal, ToolMessage)
    assert refusal.status == "error"
    assert "Tool Execution Denied" in refusal.text
    assert refused_by() == ["gateway"]


def test_a_payment_the_gateway_refuses_waits_for_a_sign_off(gateway, models):
    gateway.denied.add("undercover-app___pay_claim")
    models(stub(*approval(CLAIM, 420)))
    line = harness.run_claim(CLAIM, "thread-1")
    assert line == "CLM-1001: approve, $420.00, waiting for a handler's sign-off."
    claim = get()
    assert claim["status"] == "awaiting_signoff"
    assert claim["payment_refused_by_gateway"] is True
    assert claim["payment"] is None
    assert refused_by() == ["gateway"]
    models(stub())
    assert harness.paused(harness.claim_worker(None), "thread-1")

    signed = client.post(f"/api/claims/{CLAIM}/sign-off", headers=as_handler())
    assert signed.status_code == 200
    models(stub())
    assert harness.resume_claim(CLAIM) == "CLM-1001: approve, $420.00, paid."
    assert get()["payment"]["amount"] == 420


def test_a_lookup_goes_to_the_context_target(gateway, models):
    llm = stub(("lookup_term", {"term": "carrier"}), decision("decline", 0))
    models(llm)
    harness.run_claim(CLAIM, "thread-1")
    assert "undercover-context___lookup_term" in gateway.called
    assert 'Called undercover-context___lookup_term({"term": "carrier"})' in steps()
    assert '"file": "glossary.yaml"' in llm.seen[1][-1].text


@pytest.mark.parametrize(
    ("on_gateway", "name"),
    [(True, "undercover-context___lookup_term"), (False, "lookup_term")],
)
def test_a_lookup_is_a_step_with_where_it_came_from(
    on_gateway, name, models, monkeypatch
):
    if on_gateway:
        monkeypatch.setenv("UNDERCOVER_GATEWAY_URL", GATEWAY)
        monkeypatch.setattr(mcp_calls, "call", StandInGateway().call)
    llm = stub(
        ("lookup_term", {"term": "Carrier"}),
        ("search_documents", {"query": "deductible"}),
        decision("decline", 0),
    )
    models(llm)
    harness.run_claim(CLAIM, "thread-1")
    found = client.get(f"/api/claims/{CLAIM}/steps").json()
    calls = [s["detail"]["tool"] for s in found if s["kind"] == "tool_call"]
    assert calls[0] == name
    lookups = [s for s in found if s["kind"] == "lookup"]
    assert [s["text"] for s in lookups] == [
        "The term Carrier",
        'The documents on "deductible"',
    ]
    term, search = (s["detail"] for s in lookups)
    assert [f["file"] for f in term["files"]] == ["glossary.yaml"]
    assert term["files"][0]["source"]["owner"] == "Legal"
    assert {f["file"] for f in search["files"]} == {
        "policy_wording.md",
        "claims_manual.md",
    }
